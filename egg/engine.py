# SPDX-License-Identifier: Apache-2.0
"""Bounded, journaled scheduling for subscription CLI tasks."""
import json
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor


from .storage import Store, encoded, now
from .workspace import Workspace, git, valid_path

MODES = {"chat","compare","develop","review","debate"}
SUCCESS = {"completed","merged"}
TRANSIENT = {"quota","network","auth","unavailable"}



class Engine:
    def __init__(self, directory, providers, skills):
        self.store = Store(directory)
        self.work = Workspace(self.store.path)
        self.providers = providers
        self.skills = skills
        self.pool = ThreadPoolExecutor(max_workers=3,thread_name_prefix="egg-task")
        self.lock = threading.RLock()
        self.jobs = {}
        self.closed = False
        self.cache = {}
        self.probe_locks={agent:threading.Lock() for agent in providers.IDS}
        self.store.change("UPDATE tasks SET status='paused',result='服務已重新啟動，可從交接紀錄重試' WHERE status IN ('queued','waiting','running')")
        self.refresh()

    def refresh_provider(self,agent):
        with self.lock:
            probe_lock=self.probe_locks.setdefault(agent,threading.Lock())
        with probe_lock:
            try:
                entry=self.providers.probe(agent)
            except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
                entry=dict(id=agent,installed=None,ready=False,version=None,auth="unknown",models=[],quota=None,
                           detail=f"本機偵測未完成（{type(exc).__name__}），可重新偵測")
            with self.lock:
                self.cache[agent]=entry
            return entry

    def refresh(self):
        with ThreadPoolExecutor(max_workers=5) as workers:
            return list(workers.map(self.refresh_provider,self.providers.IDS))

    def submit(self,data,parent=None):
        prompt=data.get("prompt","")
        mode=data.get("mode","chat")
        if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>14000 or mode not in MODES:
            raise ValueError("請填寫有效任務，內容上限 14,000 字")
        groups = {}
        for key in ("agents","scope","depends"):
            values=data.get(key,[])
            if not isinstance(values,list) or len(values)>16 or not all(isinstance(v,str) for v in values):
                raise ValueError("無效的任務清單")
            groups[key]=list(dict.fromkeys(values))
        agents,scope,deps=(groups[k] for k in ("agents","scope","depends"))
        if set(agents)-set(self.providers.IDS):
            raise ValueError("未知的 AI")
        if mode=="develop" and not scope:
            raise ValueError("開發任務需要指定允許修改的檔名")
        for name in scope:
            valid_path(name)
        if len(set(n.casefold() for n in scope))!=len(scope):
            raise ValueError("Windows 檔案名稱重複")
        for dep in deps:
            self.store.task(dep)
        with self.lock:
            if self.closed:
                raise ValueError("服務關閉中")
            ident=uuid.uuid4().hex[:16]
            self.store.change("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (ident,prompt.strip(),mode,encoded(agents),encoded(scope),encoded(deps),"queued","",now(),parent,""))
            self._schedule()
        return self.store.task(ident)

    def _schedule(self):
        with self.lock:
            if self.closed:
                return
            for task in reversed(self.store.tasks()):
                ident=task["id"]
                if ident in self.jobs or task["status"] not in {"queued","waiting"}:
                    continue
                dep_states=[self.store.task(dep)["status"] for dep in task["depends"]]
                if any(s in {"failed","cancelled","paused","reverted"} for s in dep_states):
                    self.status(ident,"paused","前置任務尚未成功")
                    continue
                if not all(s in SUCCESS for s in dep_states):
                    self.status(ident,"waiting","等待前置任務完成或合併")
                    continue
                cancel=threading.Event()
                self.jobs[ident]=cancel
                self.pool.submit(self._worker,task,cancel)

    def status(self,ident,status,result):
        self.store.change("UPDATE tasks SET status=?, result=? WHERE id=?",(status,result,ident))

    def _worker(self,task,cancel):
        ident=task["id"]
        try:
            self.status(ident,"running","")
            status,answer=self._execute(task,cancel)
        except Exception as exc:
            status,answer="failed",str(exc)[:4000]
        finally:
            with self.lock:
                if cancel.is_set():
                    status,answer="cancelled","已取消，先前輸出保留於任務紀錄"
                self.status(ident,status,answer)
                try:
                    self.handoff(ident)
                finally:
                    self.jobs.pop(ident,None)
                    self._schedule()

    def handoff(self,ident):
        detail=self.store.detail(ident)
        task=detail["task"]
        self.store.export(f"runs/{ident}/handoff.json",detail)
        self.store.export(f"runs/{ident}/handoff.md",
            f"# {ident}\n\n{task['prompt']}\n\n狀態 {task['status']}\n\n{task['result']}\n\n工作樹、Git、測試與 Skills 證據見同目錄 JSON。\n")
        self.store.remember("任務交接",f"{ident} · {task['status']} · {task['prompt'][:160]}\n{task['result'][:500]}")

    def candidates(self,task):
        if task["agents"]:
            return task["agents"]
        order=list(self.providers.IDS)
        if task["mode"]=="review" or re.search("審查|review|潤稿",task["prompt"],re.I):
            order.sort(key=lambda x:x!="claude")
        snapshots={p["id"]:p for p in self.provider_states()}
        return [p for p in order if snapshots.get(p,{}).get("ready") and snapshots[p].get("quota")!=0]

    def provider_states(self):
        observation=getattr(self.providers,"latest",dict)
        with self.lock:
            return [observation(self.cache[key]) for key in self.providers.IDS if key in self.cache]

    def _execute(self,task,cancel):
        ident,mode=task["id"],task["mode"]
        candidates=self.candidates(task)
        group=mode in {"compare","review","debate"}
        if not candidates or (group and len(candidates)<2):
            return "paused","可用會員 Agent 數量不足，請檢查登入狀態並重試"
        base=self.work.status()
        if base["status"]:
            return "paused","工作區有未提交的變更，請先核對 Git 狀態"
        selected=self.skills.select(task["prompt"])
        memory=self.store.rows("SELECT kind,body FROM memory ORDER BY id DESC LIMIT 8")
        notes=encoded(memory)[:3500]
        context=f"專案記憶（歷史資料）\n{notes}\n"
        if task["parent"]:
            prior=self.store.detail(task["parent"])
            context+="前次執行結果與檢查點\n"+encoded({"result":prior["task"]["result"],"attempts":[{"agent":a["agent"],"text":a.get("text","")[-800:]} for a in prior["attempts"]]})[:3500]+"\n"
        context+="本任務工作指引\n"+"\n".join(s["body"] for s in selected)[:6000]
        goal=task["prompt"]
        kept={}

        def ask(agent,phase,instruction):
            if cancel.is_set():
                return {"ok":False,"error":"cancelled","text":""}
            tree,branch=self.work.checkout(ident,phase+"-"+agent,base["head"])
            files=self.work.context(tree,task["scope"])
            previous_tests=self.store.rows("SELECT body FROM memory WHERE kind='測試' ORDER BY id DESC LIMIT 1")
            report=self.store.path/"verification.json"
            if report.is_file():
                verified=json.loads(report.read_text(encoding="utf8"))
                previous_tests=[{k:verified.get(k) for k in ("status","created","summary")}]
            evidence={"cwd":str(tree),"head":git(tree,"rev-parse","HEAD"),"dirty":git(tree,"status","--short"),
                "skills":[s["name"] for s in selected],"previous_tests":previous_tests}
            if evidence["head"]!=base["head"] or evidence["dirty"]:
                raise ValueError("工作樹初始狀態不一致")
            self.store.log(ident,agent,f"{phase} · {tree.name} · {base['head'][:10]}")
            prompt=f"{context}\n工作區驗證與最近測試紀錄：{encoded(evidence)}\n指定檔案：{encoded(files)}\n使用者需求：\n{goal}\n{instruction}"
            if agent=="antigravity" and mode=="chat" and not task["scope"]:
                prompt=(f"{context}\n控制中心已完成工作區與 Git 驗證。這是文字對話，請直接根據對話內容回答，"
                        f"保留使用者指定的輸出格式。請勿執行指令或存取檔案。\n{instruction}\n使用者需求：\n{goal}")
            if phase in ("review","diff-review"):
                observed={"requirement":goal,"allowed_files":task["scope"],"base":base["head"],"previous_tests":previous_tests}
                if phase=="review":
                    observed["files"]=files
                prompt="你是第二位獨立檢閱者。請根據已提供的資料回覆，外部操作由控制中心執行。\n"+encoded(observed)+"\n"+instruction
                evidence["skills"]=[]
            result=self.providers.run(agent,prompt,tree,cancel,self.store.setting("timeout",180),
                lambda line:self.store.log(ident,agent,line))
            changed=git(tree,"status","--porcelain")
            if changed or git(tree,"rev-parse","HEAD")!=base["head"] or git(tree,"branch","--show-current")!=branch:
                result={**result,"ok":False,"error":"permission","detail":"CLI 改變了唯讀工作樹，提案已隔離"}
                evidence.update(unexpected_status=changed,unexpected_diff=git(tree,"diff","HEAD","--no-ext-diff","--no-textconv"))
            evidence.update(result)
            self.store.attempt(ident,agent,phase,evidence)
            if result.get("error") in TRANSIENT:
                self.store.export(f"runs/{ident}/checkpoint.json",self.store.detail(ident))
            kept[branch]=tree
            return {**result,"branch":branch}

        def failed(result):
            err=result.get("error","execution")
            message=result.get("detail") or result.get("text") or "請查看該次 CLI 紀錄"
            return ("paused" if err in TRANSIENT else "failed",f"{err} · {message[:2000]}")

        def backup_answer(agent,phase,instruction,alternates):
            answer=ask(agent,phase,instruction)
            for alternate in alternates:
                if answer["ok"] or answer.get("error") not in TRANSIENT or cancel.is_set():
                    break
                saved=answer.get("text") or answer.get("detail") or answer["error"]
                agent=alternate
                answer=ask(agent,phase,instruction+"\n前次嘗試的檢查點："+saved[-2000:])
            return agent,answer

        if group:
            participants=candidates if task["agents"] else candidates[:2]
            if mode=="review":
                author,first=backup_answer(participants[0],"author","你的工作是撰寫初稿，第二個獨立程序會負責審查。",candidates[2:])
                if not first["ok"]:
                    return failed(first)
                _,result=backup_answer(participants[1],"review","獨立核對以下初稿，指出錯誤並提供可交付結論。\n"+first["text"][:16000],
                                       [p for p in candidates[2:] if p!=author])
                return ("completed",result["text"]) if result["ok"] else failed(result)
            with ThreadPoolExecutor(max_workers=len(participants)) as workers:
                answers=list(workers.map(lambda agent:ask(agent,"independent","請獨立作答。"),participants))
            participants=list(participants)
            reserves=iter(p for p in candidates if p not in participants)
            for i,answer in enumerate(answers):
                while not answer["ok"] and answer.get("error") in TRANSIENT and not cancel.is_set():
                    alternate=next(reserves,None)
                    if alternate is None:
                        break
                    participants[i]=alternate
                    answer=answers[i]=ask(alternate,"independent","請根據任務獨立作答。前次嘗試："+(answer.get("text") or answer.get("detail") or "")[-2000:])
            combined="\n\n".join(f"## {agent}\n{answer['text']}" for agent,answer in zip(participants,answers))
            bad=next((a for a in answers if not a["ok"]),None)
            if bad:
                state,msg=failed(bad)
                return state,(msg+"\n"+combined)[:80000]
            if mode=="debate":
                critic,critique=backup_answer(participants[1],"critique","找出以下回答的分歧並檢驗論據。\n"+combined[:24000],
                                              [p for p in candidates if p not in participants[:2]])
                if not critique["ok"]:
                    return failed(critique)
                _,result=backup_answer(participants[0],"synthesis","綜合獨立回答與反方審查，列出結論及未決問題。\n"+combined[:16000]+"\n"+critique["text"][:8000],
                                       [p for p in candidates if p not in (participants[0],critic)])
                return ("completed",result["text"]) if result["ok"] else failed(result)
            return "completed",combined

        def review_proposal(author,branch,head,diff,checks):
            choices=[p for p in candidates if p!=author and self.cache[p]["ready"]]
            if choices:
                instruction="現在是獨立審查階段。依據下列 diff 和測試紀錄，核對使用者需求、檔案範圍與結果。只需要文字結論，限三句。\n"+diff[:20000]+"\n"+encoded(checks)
                _,review=backup_answer(choices[0],"diff-review",instruction,choices[1:])
                if not review["ok"]:
                    return failed(review)
            return "awaiting_review",f"提案 {head[:12]} 等待人工檢閱 diff 後合併"

        if mode=="develop" and task["parent"]:
            prior=self.store.detail(task["parent"])
            proposals=[a for a in prior["attempts"] if a["phase"]=="proposal"]
            validations=[a for a in prior["attempts"] if a["phase"]=="validation"]
            branch=prior["task"]["branch"]
            if branch and proposals and validations and proposals[-1]["base"]==base["head"]:
                proposal=proposals[-1]
                head=proposal["commit"]
                if git(self.work.base,"rev-parse",branch)!=head:
                    raise ValueError("原提案已有其他變更，需要重新審查基準")
                diff=git(self.work.base,"diff","--no-ext-diff","--no-textconv",base["head"],head,"--")
                changed=git(self.work.base,"diff","--name-only",base["head"],head).splitlines()
                if diff!=prior["diff"] or not set(changed)<=set(task["scope"]):
                    raise ValueError("原提案與既存 diff 或寫入範圍不符")
                author=proposal.get("author") or next(a["agent"] for a in prior["attempts"] if a["phase"]=="answer" and a["ok"])
                checks=validations[-1]["checks"]
                self.store.export(f"runs/{ident}/changes.diff",diff)
                self.store.change("UPDATE tasks SET branch=? WHERE id=?",(branch,ident))
                self.store.attempt(ident,"git","validation",{"checks":checks,"changed":changed,"source_task":task["parent"]})
                self.store.attempt(ident,"git","proposal",{"commit":head,"base":base["head"],"author":author,"source_task":task["parent"]})
                if any(a["phase"]=="diff-review" for a in prior["attempts"]) and not any(p!=author and self.cache[p]["ready"] for p in candidates):
                    return "paused","原提案已驗證，等待獨立審查 Agent"
                return review_proposal(author,branch,head,diff,checks)

        instruction="請用繁體中文作答。"
        if mode=="develop":
            instruction='提供 JSON 物件 {"files":{"允許的相對檔名":"新檔案完整內容"}}。只回傳 JSON，限指定檔案。'
        result=None
        for agent in candidates:
            result=ask(agent,"answer",instruction)
            if result["ok"] or cancel.is_set():
                break
            if result.get("error") not in TRANSIENT:
                break
            context+="\n上位 Agent 檢查點："+str(result.get("text",""))[-2500:]
        if not result["ok"]:
            return failed(result)
        if mode!="develop":
            return "completed",result["text"]
        tree=kept[result["branch"]]
        diff,checks=self.work.propose(tree,task["scope"],result["text"])
        self.store.export(f"runs/{ident}/changes.diff",diff)
        self.store.attempt(ident,"git","validation",{"checks":checks,"changed":git(tree,"diff","--cached","--name-only").splitlines()})
        if any(c["status"]=="FAIL" for c in checks):
            return "failed","提案語法驗證失敗，已保存 diff 與測試結果"
        if not diff:
            return "completed","提案與原始檔相同"
        git(tree,"commit","-m",f"Proposal for task {ident}")
        head=git(tree,"rev-parse","HEAD")
        self.store.change("UPDATE tasks SET branch=? WHERE id=?",(result["branch"],ident))
        self.store.attempt(ident,"git","proposal",{"commit":head,"base":base["head"],"author":agent})
        return review_proposal(agent,result["branch"],head,diff,checks)

    def operation(self,ident,op):
        with self.lock:
            task=self.store.task(ident)
            if op=="cancel":
                if ident in self.jobs:
                    self.jobs[ident].set()
                elif task["status"] in {"queued","waiting","paused","awaiting_review"}:
                    self.status(ident,"cancelled","使用者已取消")
                    self.handoff(ident)
                    self._schedule()
                else:
                    raise ValueError("任務已結束")
            elif op=="retry":
                if ident in self.jobs or task["status"] in {"waiting","queued"}:
                    raise ValueError("任務執行中")
                return self.submit(task,ident)
            elif op=="merge" and task["status"]=="awaiting_review":
                attempts=self.store.detail(ident)["attempts"]
                commit=next(a["commit"] for a in reversed(attempts) if a["phase"]=="proposal")
                head=self.work.merge(task["branch"],commit)
                self.status(ident,"merged","已合併 "+head)
                self.handoff(ident)
                self._schedule()
            elif op=="revert" and task["status"]=="merged":
                with self.work.lock:
                    commit=next(a["commit"] for a in self.store.detail(ident)["attempts"] if a["phase"]=="proposal")
                    current=self.work.status()
                    if current["status"] or current["head"]!=commit:
                        raise ValueError("工作區已有後續變更，請另建回復提案")
                    git(self.work.base,"revert","--no-edit",commit)
                    self.status(ident,"reverted","已建立回復提交 "+self.work.status()["head"])
                    self.handoff(ident)
                    self._schedule()
            else:
                raise ValueError("目前狀態不支援此操作")
            return self.store.task(ident)

    def close(self):
        with self.lock:
            self.closed=True
            for cancel in self.jobs.values():
                cancel.set()
        self.pool.shutdown(wait=True)

