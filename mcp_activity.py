"""A bounded, in-memory view of the documents returned by MCP."""
from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QLabel,
                               QPushButton, QPlainTextEdit, QListWidget, QListWidgetItem)

TITLES = {"work":"작업 컨텍스트", "context":"필수 컨텍스트", "search":"문서 검색", "rules":"컨텍스트 조회",
          "list":"목록 조회", "get":"원문 조회"}


class Activity(QWidget):
    def __init__(self):
        super().__init__()
        layout=QVBoxLayout(self)
        bar=QHBoxLayout()
        bar.addWidget(QLabel("이번 실행 중 최근 100건 · 질문과 응답은 메모리에만 보관"))
        bar.addStretch()
        clear=QPushButton("기록 지우기")
        clear.clicked.connect(self.clear)
        bar.addWidget(clear)
        layout.addLayout(bar)
        split=QSplitter(Qt.Orientation.Horizontal)
        self.rows=QListWidget()
        self.detail=QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setPlaceholderText("MCP 호출이 들어오면 반환한 문서와 내용을 표시합니다.")
        split.addWidget(self.rows)
        split.addWidget(self.detail)
        split.setSizes([230,550])
        layout.addWidget(split)
        self.rows.currentItemChanged.connect(self.show_row)
        self.unseen=0

    def clear(self):
        self.rows.clear()
        self.detail.clear()
        self.unseen=0

    def show_row(self, item, previous):
        self.detail.setPlainText(item.data(Qt.ItemDataRole.UserRole) if item else "")

    def add(self, event, visible):
        when, channel, action, args, result, outcome=event
        stamp=datetime.fromtimestamp(when).strftime("%H:%M:%S")
        origin="원격" if channel=="remote" else "로컬"
        title=TITLES.get(action,action)
        ctx=result.get("required_context",{})
        status=result.get("status",ctx.get("status"))
        if status and status!="ready":
            outcome="컨텍스트 누락"
        label=f"{stamp}   {origin} · {title}"
        lines=[label+"   "+outcome, result.get("repository","")+"  "+result.get("commit","")]
        if args:
            if action=="work":
                lines.extend([args[0][0], ", ".join(result.get("scopes", []))])
            if action=="search":
                lines.extend(["검색어   "+args[0],"모듈   "+(args[3] or "전체")])
            elif action=="rules":
                category,modules=args[0]
                lines.append("범위   "+category+"  "+", ".join(modules))
            elif action=="get":
                lines.append("원문 위치   "+str(args[1]))
        if action=="search" and outcome=="응답":
            label+=f'  {len(result.get("results",[]))}건'
        elif outcome!="응답":
            label+="   "+outcome
        if result.get("unavailable") or ctx.get("unavailable"):
            lines.append("누락   "+str(result.get("unavailable",[])+ctx.get("unavailable",[])))
        if "paths" in result:
            lines.extend(["","문서 목록",*result["paths"]])
        for heading, docs in (("검색 결과",result.get("results",[])),
                              ("문서 원문",[result] if "text" in result else []),
                              ("적용 컨텍스트",result.get("contexts",result.get("rules",[]))),
                              ("필수 컨텍스트",ctx.get("documents",[]))):
            if docs:
                lines.extend(["",heading+"  ·  "+str(len(docs))])
            for doc in docs:
                lines.extend(["",doc["path"],doc.get("title",""),doc["text"]])
        body="\n".join(lines)
        if len(body)>160000:
            body=body[:160000]+"\n… 화면 표시 분량 초과"
        follow=not visible or self.rows.currentRow()<=0
        item=QListWidgetItem(label)
        item.setToolTip(label)
        item.setData(Qt.ItemDataRole.UserRole,body)
        self.rows.insertItem(0,item)
        if self.rows.count()>100:
            self.rows.takeItem(100)
        if follow:
            self.rows.setCurrentItem(item)
            self.rows.scrollToTop()
        if not visible:
            self.unseen+=1
        return label
