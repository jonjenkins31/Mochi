"""First single-avatar consumer: existing Mochi chat/voice, shared Avatar renderer."""
from PySide6 import QtCore,QtGui,QtWidgets
from PySide6.QtWebEngineWidgets import QWebEngineView
from modules.jaeger_avatar import Session
from modules import jaeger_agent as mind
from interfaces.chat import ChatTab

class AvatarChat(ChatTab):
    def _revoice(self,spoken):
        from core import persona,expressive
        character=self.character_of()
        prompt=expressive.prompt_for(character,persona.compose(persona.read(character.root),spoken=spoken))
        mind.set_persona(self.app,prompt)

class AvatarWindow:
    def __init__(self,app):
        self.app=app;self.session=Session(app.bus);self.closed=False
        self.widget=QtWidgets.QWidget();self.widget.setWindowTitle('Mochi · live avatar');self.widget.resize(1100,720)
        self.widget.setStyleSheet('QWidget{background:#0b0d16;color:#eef0f8;} QPushButton,QComboBox,QLineEdit{background:#1c2034;border:1px solid #2b3048;border-radius:7px;padding:7px;} QPushButton:hover{border-color:#5fe0d0;}')
        layout=QtWidgets.QVBoxLayout(self.widget);header=QtWidgets.QHBoxLayout();layout.addLayout(header)
        header.addWidget(QtWidgets.QLabel('Mochi · live 3D avatar'));self.status=QtWidgets.QLabel('Connecting…');header.addWidget(self.status);header.addStretch()
        self.expression=QtWidgets.QComboBox();self.expression.addItems(self.session.character.expressions);header.addWidget(self.expression)
        perform=QtWidgets.QPushButton('Perform');perform.clicked.connect(lambda:self.session.expression(self.expression.currentText()));header.addWidget(perform)
        stop=QtWidgets.QPushButton('Stop');stop.clicked.connect(self._stop);header.addWidget(stop)
        splitter=QtWidgets.QSplitter();layout.addWidget(splitter)
        self.web=QWebEngineView();splitter.addWidget(self.web)
        self.chat=AvatarChat(app,(QtCore,QtGui,QtWidgets),lambda:self.session.character);splitter.addWidget(self.chat.widget);splitter.setSizes([620,460]);self.chat._revoice(False)
        self.web.loadFinished.connect(lambda ok:self.status.setText('Renderer loaded' if ok else 'Renderer failed to load'))
        self.timer=QtCore.QTimer(self.widget);self.timer.timeout.connect(self.session.tick);self.timer.start(33)
        self._pending_state=None;app.bus.subscribe(mind.AGENT_STATE,self._agent)
        self.state_timer=QtCore.QTimer(self.widget);self.state_timer.timeout.connect(self._state);self.state_timer.start(100)
    def _stop(self):
        from jaeger_os import topics
        self.app.bus.publish(topics.SpeakerStop())
        self.session.command('stop')
        node=self.app.supervisor.node('mind')
        runtime=getattr(node,'runtime',None)
        if runtime is not None:runtime.interrupt(session_key=self.chat.session)

    def _agent(self,msg):self._pending_state=getattr(msg,'state','')
    def _state(self):
        state=self._pending_state;self._pending_state=None
        action=self.session.manifest['activity'].get(state)
        if action:self.session.expression(action)
        elif state=='idle' and self.session.controller.snapshot()['emotion']==self.session.manifest['activity'].get('thinking'):self.session.command('stop')
    def start(self):self.web.setUrl(QtCore.QUrl(self.session.start()));self.widget.show()
    def close(self):
        if self.closed:return
        self.closed=True;self.timer.stop();self.state_timer.stop();self.chat.close()
        self.app.bus.unsubscribe(mind.AGENT_STATE,self._agent);self.web.setUrl(QtCore.QUrl('about:blank'));self.session.close();self.widget.close()

def make_player(app,spec):
    window=AvatarWindow(app);window.start();return window
