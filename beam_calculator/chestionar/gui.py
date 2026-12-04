"""Interfață locală PySide6; generarea rulează în afara firului interfeței."""
import json
import time
from dataclasses import asdict
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QThread, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QShortcut, QKeySequence, QFontDatabase, QFont
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLabel,QPushButton,QCheckBox,QRadioButton,QButtonGroup,QTabWidget,QScrollArea,QListWidget,
    QListWidgetItem,QAbstractItemView,QPlainTextEdit,QMessageBox,QFileDialog,QInputDialog,QSplitter,
    QTableWidget,QTableWidgetItem,QGroupBox,QDialog,QComboBox)
from .. import armare as arm
from .intrebari import Intrebare
from .sesiune import REGULI_TEXT
from .sectiune import Parametri

MOTIVE = ['prea multe bare','bare prea groase','rând mixt','rândul 2 inutil','diametre prea multe',
          'rând 1 prea plin','rând 1 prea gol','prea multă armătură','greu de executat',
          'prea multe familii','prea multe tranziții','primul rând discontinuu']


class DesenGrinda(QWidget):
    """Elevație: lungimi la scară, înălțime schematică; secțiunile sunt în detalii."""
    def __init__(self,q,s):
        super().__init__()
        self.q,self.s=q,s
        self.setMinimumSize(220,155)
        self.setMaximumHeight(175)

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ctx,s=self.q.context,self.s
        colors=['#187e94','#bd6130','#735da8','#3a8755','#a64670','#6b7292','#827122']
        families={}
        for kind,seq in [('R',s.reazeme),('C',s.campuri)]:
            for v in seq: families.setdefault((kind,v.cfg),len(families))
        x=[15.]
        for length in ctx.lungimi: x.append(x[-1]+length/sum(ctx.lungimi)*(self.width()-30))
        painter.setBrush(QColor('#edf2f6'))
        painter.setPen(QColor('#718096'))
        painter.drawRect(QRectF(15,57,self.width()-30,33))
        for i,v in enumerate(s.reazeme):
            family=families['R',v.cfg]
            painter.setPen(QPen(QColor(colors[family%len(colors)]),4))
            a=max(15,x[i]-(x[i]-x[i-1])*.28) if i else 15
            b=min(self.width()-15,x[i]+(x[i+1]-x[i])*.28) if i<ctx.n else x[i]
            painter.drawLine(int(a),63,int(b),63)
            painter.setPen(QColor('#25374b'))
            painter.drawText(QRectF(x[i]-24,20,48,30),Qt.AlignmentFlag.AlignCenter,f'R{i}\nF{family+1}')
            painter.drawLine(int(x[i]),90,int(x[i]-5),100)
            painter.drawLine(int(x[i]),90,int(x[i]+5),100)
        for i,v in enumerate(s.campuri):
            family=families['C',v.cfg]
            painter.setPen(QPen(QColor(colors[family%len(colors)]),4))
            painter.drawLine(int(x[i]+5),83,int(x[i+1]-5),83)
            painter.setPen(QColor('#25374b'))
            painter.drawText(QRectF(x[i],103,x[i+1]-x[i],40),Qt.AlignmentFlag.AlignCenter,
                             f'C{i+1} · F{family+1}\n{ctx.lungimi[i]:g} m')
        painter.drawText(6,153,'Lungimi la scară · înălțime schematică')


class DetaliiGrinda(QDialog):
    def __init__(self,q,s,p,parent=None):
        super().__init__(parent)
        from .sectiune import evalueaza
        self.setWindowTitle('Secțiuni și verificări — fiecare parte a reazemelor comune')
        self.resize(1060,800)
        outer=QVBoxLayout(self)
        outer.addWidget(QLabel('Reazemul comun folosește aceeași configurație pe ambele părți. Secțiunile de mai jos sunt la scară.'))
        scroll=QScrollArea(); scroll.setWidgetResizable(True); outer.addWidget(scroll)
        content=QWidget(); grid=QGridLayout(content); scroll.setWidget(content)
        parts=[]
        for i,(contexts,value) in enumerate(zip(q.context.reazeme,s.reazeme)):
            for j,c in enumerate(contexts): parts.append((f'R{i} · partea {j+1}',c,value))
        for i,(c,value) in enumerate(zip(q.context.campuri,s.campuri)): parts.append((f'C{i+1}',c,value))
        for index,(name,c,value) in enumerate(parts):
            actual=evalueaza(c,value.cfg,p)
            box=QGroupBox(name); layout=QVBoxLayout(box)
            layout.addWidget(QLabel(f'{c.b:g} × {c.h:g} mm · c={c.c:g} · Øw={c.etrier:g}\n{c.beton} · {c.dc} · MEd={c.med:.2f} kNm'))
            layout.addWidget(Desen(Intrebare(c,[actual],q.seed),actual,p))
            info=QLabel(f'{actual.text}\nAs={actual.As:.1f} mm² · MRd={actual.mrd:.2f} kNm\n'
                        f'MRd/MEd={actual.mrd/c.med:.4f}\nLiber={actual.liber:.1f} mm · ρ={actual.rho:.3%} · x/d={actual.xi:.3f}')
            info.setWordWrap(True); layout.addWidget(info)
            grid.addWidget(box,index//3,index%3)


def text_grinda(q,s):
    lines=[]
    for i,(c,v) in enumerate(zip(q.context.zone,s.zone)):
        name=f'R{i}' if i<=q.context.n else f'C{i-q.context.n}'
        amin=min(other.zone[i].As for other in q.solutii)
        lines += [f'{name}: {v.text}',f'As {v.As:.1f} mm² ({v.As/amin-1:+.1%}) · MRd {v.mrd:.2f} kNm',
                  f'MEd {c.med:.2f} · raport {v.mrd/c.med:.4f} · liber {v.liber:.1f} mm']
    for i,field in enumerate(s.campuri):
        ratio=field.As/max(s.reazeme[i].As,s.reazeme[i+1].As)
        lines.append(f'C{i+1}: As/max(reazeme) = {ratio:.1%} > 50%')
    return '\n'.join(lines)


class Desen(QWidget):
    def __init__(self, q, s, p):
        super().__init__()
        self.q,self.s,self.p = q,s,p
        self.setMinimumSize(180,230)

    def paintEvent(self, event):
        c,s,p = self.q.context,self.s,self.p
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = min((self.width()-30)/c.b,(self.height()-30)/c.h)
        ox,oy = (self.width()-c.b*scale)/2,15
        painter.translate(ox,oy)
        painter.scale(scale,scale)
        painter.setPen(QPen(QColor('#778698'),1.4/scale))
        painter.setBrush(QColor('#f2f5f8'))
        painter.drawRect(QRectF(0,0,c.b,c.h))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor('#798a9d'),c.etrier))
        side = p.c_lat+c.etrier/2
        top = c.c+c.etrier/2
        painter.drawRoundedRect(QRectF(side,top,c.b-2*side,c.h-2*top),8,8)
        painter.setPen(Qt.PenStyle.NoPen)
        ys = arm.y_randuri(s.cfg,c.c,c.etrier,c.sectiune(s.cfg,p).e)
        for row,y in zip(s.cfg,ys):
            diam = arm.ordine_rand(row)
            gap = (c.b-2*p.c_lat-2*c.etrier-sum(diam))/(len(diam)-1)
            x = p.c_lat+c.etrier
            for d in diam:
                painter.setBrush(QColor('#147d92') if d==max(diam) else QColor('#df9049'))
                yy = y if c.zona=='reazem' else c.h-y
                painter.drawEllipse(QRectF(x,yy-d/2,d,d))
                x += d+gap


class Curba(QWidget):
    def __init__(self):
        super().__init__()
        self.scores=[]
        self.setMinimumHeight(170)

    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),QColor('#f7fafc'))
        p.setPen(QColor('#334155'))
        p.drawText(10,18,'Acuratețe mobilă (50): liniar — albastru; lexicografic — portocaliu')
        p.drawText(8,40,'100%')
        p.drawText(8,self.height()-10,'0%')
        if not self.scores: return
        width,height=self.width()-55,self.height()-55
        for column,color in [(0,'#147d92'),(1,'#da8134')]:
            values=[sum(x[column] for x in self.scores[max(0,i-49):i+1])/len(self.scores[max(0,i-49):i+1])
                    for i in range(len(self.scores))]
            p.setPen(QPen(QColor(color),2))
            for i in range(1,len(values)):
                p.drawLine(45+int((i-1)*width/max(1,len(values)-1)),35+int((1-values[i-1])*height),
                           45+int(i*width/max(1,len(values)-1)),35+int((1-values[i])*height))


class Worker(QThread):
    rezultat=Signal(object)
    eroare=Signal(str)

    def __init__(self,sesiune):
        super().__init__()
        self.sesiune=sesiune

    def run(self):
        try: self.rezultat.emit(self.sesiune.genereaza(self.isInterruptionRequested))
        except Exception as exc: self.eroare.emit(str(exc))


class Fereastra(QMainWindow):
    def __init__(self,sesiune):
        super().__init__()
        # Qt offscreen pe Windows nu încarcă automat fonturile sistemului.
        if not QFontDatabase.families():
            for path in ('C:/Windows/Fonts/segoeui.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
                ident=QFontDatabase.addApplicationFont(path)
                if ident>=0:
                    font=QFont(QFontDatabase.applicationFontFamilies(ident)[0],10)
                    QApplication.instance().setFont(font)
                    self.setFont(font)
                    break
        self.s=sesiune
        self.worker=None
        self.closing=False
        self.q=None
        self.setWindowTitle('Atelier de armare · Chestionarul preferințelor')
        self.resize(1250,900)
        self.tabs=QTabWidget()
        self.setCentralWidget(self.tabs)
        question=QWidget()
        layout=QVBoxLayout(question)
        self.titlu=QLabel('Pregătesc întrebarea…')
        self.titlu.setWordWrap(True)
        layout.addWidget(self.titlu)
        self.status=QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.card_scroll=QScrollArea()
        self.card_scroll.setWidgetResizable(True)
        layout.addWidget(self.card_scroll,3)
        bottom=QHBoxLayout()
        self.ranking=QListWidget()
        self.ranking.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.ranking.setMaximumHeight(150)
        ranking_box=QGroupBox('Clasament — trage în ordinea preferată')
        rl=QVBoxLayout(ranking_box)
        rl.addWidget(self.ranking)
        self.rank_button=QPushButton('Trimite clasamentul')
        self.rank_button.clicked.connect(lambda:self.trimite('clasament'))
        rl.addWidget(self.rank_button)
        bottom.addWidget(ranking_box,1)
        reasons=QGroupBox('Motive — obligatoriu la „niciuna”')
        grid=QGridLayout(reasons)
        self.motive=[]
        for i,text in enumerate(MOTIVE):
            cb=QCheckBox(text)
            self.motive.append(cb)
            grid.addWidget(cb,i//3,i%3)
        self.comment=QPlainTextEdit()
        self.comment.setPlaceholderText('Comentariu liber…')
        self.comment.setMaximumHeight(60)
        grid.addWidget(self.comment,(len(MOTIVE)+2)//3,0,1,3)
        bottom.addWidget(reasons,2)
        layout.addLayout(bottom)
        buttons=QHBoxLayout()
        self.guess=QCheckBox('Modul „ghicește”')
        self.guess.setChecked(True)
        buttons.addWidget(self.guess)
        self.choose=QPushButton('Aleg soluția selectată')
        self.choose.clicked.connect(lambda:self.trimite('alegere'))
        buttons.addWidget(self.choose)
        self.equal=QPushButton('Sunt echivalente')
        self.equal.clicked.connect(lambda:self.trimite('echivalente'))
        buttons.addWidget(self.equal)
        self.none=QPushButton('Niciuna acceptabilă')
        self.none.clicked.connect(lambda:self.trimite('niciuna'))
        buttons.addWidget(self.none)
        self.next=QPushButton('Următoarea →')
        self.next.clicked.connect(self.urmatoarea)
        buttons.addWidget(self.next)
        layout.addLayout(buttons)
        self.tabs.addTab(question,'Întrebarea')
        system=QWidget()
        sl=QVBoxLayout(system)
        self.plot=Curba()
        sl.addWidget(self.plot)
        self.report=QPlainTextEdit()
        self.report.setReadOnly(True)
        sl.addWidget(self.report,2)
        self.coverage=QTableWidget(16,3)
        self.coverage.setHorizontalHeaderLabels(['Mică','Medie','Mare'])
        self.coverage.setVerticalHeaderLabels([f'{b} mm / {z}' for b in (200,250,300,350,400,450,500,600) for z in ('camp','reazem')])
        self.coverage.setMaximumHeight(230)
        sl.addWidget(self.coverage)
        controls=QHBoxLayout()
        export=QPushButton('Exportă regulile, modelul și raportul…')
        export.clicked.connect(self.exporta)
        controls.addWidget(export)
        self.retrain=QPushButton('Reconstruiește din jurnal')
        self.retrain.clicked.connect(self.reantreneaza)
        controls.addWidget(self.retrain)
        sl.addLayout(controls)
        self.tabs.addTab(system,'Sistemul tău de armare')
        history=QWidget()
        hl=QVBoxLayout(history)
        hl.addWidget(QLabel('Dublu clic pentru a revizui alegerea. Originalul rămâne în jurnal; predicția revizuită nu intră în acuratețe.'))
        self.history=QListWidget()
        self.history.itemDoubleClicked.connect(self.revizuieste)
        hl.addWidget(self.history)
        self.tabs.addTab(history,'Istoric și consistență')
        config=QWidget()
        cl=QVBoxLayout(config)
        note=QLabel('Parametrii sesiunii sunt fixați pentru reproductibilitate. Poți edita JSON-ul de mai jos pentru o sesiune nouă.\n'
                    'Zone critice DCM/DCH: implicit x/d ≤ 0,25. ρmax sunt plafoane suplimentare. Nu este o verificare completă de ductilitate P100.')
        note.setWordWrap(True)
        cl.addWidget(note)
        self.config_text=QPlainTextEdit(json.dumps(asdict(self.s.p),ensure_ascii=False,indent=2))
        self.mode=QComboBox()
        self.mode.addItem('Secțiune de grindă','sectiune')
        self.mode.addItem('Grindă continuă — familii și tranziții','continua')
        self.mode.setCurrentIndex(1 if self.s.p.mod=='continua' else 0)
        self.mode.currentIndexChanged.connect(self.schimba_mod_config)
        cl.addWidget(self.mode)
        cl.addWidget(self.config_text)
        self.new_session=QPushButton('Creează sesiune nouă cu acești parametri…')
        self.new_session.clicked.connect(self.sesiune_noua)
        cl.addWidget(self.new_session)
        self.tabs.addTab(config,'Parametri și domeniu')
        for i in range(5):
            shortcut=QShortcut(QKeySequence(str(i+1)),self)
            shortcut.activated.connect(lambda i=i:self.tasta(i))
        self.actualizeaza_panou()
        if self.s.curenta:
            self.afiseaza(Intrebare.din_dict(self.s.curenta[1]['intrebare']),persist=False)
        else: self.urmatoarea()

    def activeaza(self,enabled):
        for widget in (self.choose,self.equal,self.none,self.rank_button,self.ranking,self.comment,*self.motive):
            widget.setEnabled(enabled)
        self.next.setEnabled(not enabled)

    def urmatoarea(self):
        if self.s.curenta or (self.worker and self.worker.isRunning()): return
        self.activeaza(False)
        self.next.setEnabled(False)
        self.retrain.setEnabled(False)
        self.history.setEnabled(False)
        self.status.setText('Generez și verific soluții comparabile…')
        self.worker=Worker(self.s)
        self.worker.rezultat.connect(self.afiseaza)
        self.worker.eroare.connect(self.eroare_generare)
        self.worker.start()

    def eroare_generare(self,text):
        if self.closing: return
        self.status.setText(text)
        self.next.setEnabled(True)
        self.retrain.setEnabled(True)
        self.history.setEnabled(True)

    def afiseaza(self,q,persist=True):
        if self.closing: return
        if persist: self.s.prezinta(q)
        self.q=q
        self.started=time.monotonic()
        c=q.context
        self.titlu.setText(f'<b>Întrebarea {len(self.s.raspunsuri)+1} · {"CALIBRARE — bandă largă" if q.calibrare else "Soluții comparabile"}</b><br>'
                           f'b × h = {c.b:g} × {c.h:g} mm · c = {c.c:g} mm · etrier Ø{c.etrier:g} · {c.beton} · B500C · {c.dc} · {c.zona} · '
                           f'MEd = {c.med:.2f} kNm · zonă critică: {"da" if c.critic else "nu"}')
        if hasattr(c,'campuri'):
            geometry='; '.join(f'D{i+1}: L={length:g} m, {part.b:g}×{part.h:g} mm' for i,(length,part) in enumerate(zip(c.lungimi,c.campuri)))
            self.titlu.setText(f'<b>Întrebarea {len(self.s.raspunsuri)+1} · GRINDĂ CONTINUĂ · '
                               f'{"CALIBRARE — bandă largă" if q.calibrare else "Comparabilitate pe fiecare zonă"}</b><br>'
                               f'{geometry}<br>{c.beton} · B500C · {c.dc} · reazeme interioare comune · As câmp > 50% din max(reazeme)')
        self.status.setText('Alege cardul, apoi trimite; tastele 1–5 trimit direct alegerea. Predicția este deja înregistrată.')
        box=QWidget()
        row=QHBoxLayout(box)
        self.group=QButtonGroup(self)
        self.never=[]
        self.ranking.clear()
        amin=min(s.As for s in q.solutii)
        for i,s in enumerate(q.solutii):
            card=QGroupBox(f'Soluția {i+1}')
            col=QVBoxLayout(card)
            select=QRadioButton(f'Aleg soluția {i+1}')
            self.group.addButton(select,i)
            col.addWidget(select)
            if hasattr(s,'zone'):
                col.addWidget(DesenGrinda(q,s))
                col.addWidget(QLabel(f'{s.familii} familii · {s.tranzitii} tranziții\nΣAs zone = {s.As:.0f} mm² ({s.As/amin-1:+.1%})'))
                values=QPlainTextEdit(text_grinda(q,s)); values.setReadOnly(True); values.setMinimumHeight(160)
                col.addWidget(values,1)
                details=QPushButton('Secțiuni la scară / ambele părți…')
                details.clicked.connect(lambda _=False,s=s:DetaliiGrinda(q,s,self.s.p,self).exec())
                col.addWidget(details)
            else:
                notation=QLabel(s.text)
                notation.setWordWrap(True)
                col.addWidget(notation)
                col.addWidget(Desen(q,s,self.s.p),1)
                label=QLabel(f'As = {s.As:.1f} mm²\nMRd = {s.mrd:.2f} kNm\nMRd/MEd = {s.mrd/c.med:.4f}\n'
                             f'Surplus As = {s.As/amin-1:+.1%}\nLiber minim = {s.liber:.1f} mm\n'
                             f'ρ = {s.rho:.3%} · x/d = {s.xi:.3f}')
                col.addWidget(label)
            never=QCheckBox('Niciodată așa')
            self.never.append(never)
            if hasattr(s,'zone'): col.insertWidget(1,never)
            else: col.addWidget(never)
            row.addWidget(card,1)
            ranking_text=f'{s.familii} familii / {s.tranzitii} tranziții' if hasattr(s,'zone') else s.text
            item=QListWidgetItem(f'{i+1}. {ranking_text}')
            item.setToolTip(s.text)
            item.setData(Qt.ItemDataRole.UserRole,i)
            self.ranking.addItem(item)
        old=self.card_scroll.takeWidget()
        if old: old.deleteLater()
        self.card_scroll.setWidget(box)
        self.comment.clear()
        for cb in self.motive: cb.setChecked(False)
        for cb in self.motive:
            cb.setVisible(self.s.p.mod=='continua' or cb.text() not in ('prea multe familii','prea multe tranziții','primul rând discontinuu'))
        self.activeaza(True)
        self.retrain.setEnabled(True)
        self.history.setEnabled(True)

    def tasta(self,i):
        if self.tabs.currentIndex()!=0 or not self.s.curenta or self.comment.hasFocus(): return
        if self.q and i<len(self.q.solutii):
            self.group.button(i).setChecked(True)
            self.trimite('alegere')

    def trimite(self,tip):
        if not self.s.curenta: return
        order=[self.group.checkedId()] if tip=='alegere' else []
        if tip=='clasament': order=[self.ranking.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.ranking.count())]
        response={'tip':tip,'ordine':order,'niciodata':[i for i,cb in enumerate(self.never) if cb.isChecked()],
                  'motive':[cb.text() for cb in self.motive if cb.isChecked()],'comentariu':self.comment.toPlainText()}
        try: stored=self.s.raspunde(response,time.monotonic()-self.started)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,'Răspuns nesalvat',str(exc))
            return
        self.activeaza(False)
        for cb in self.never: cb.setEnabled(False)
        message='Răspuns salvat automat.'
        if self.guess.isChecked() and order:
            message+=f' Modelul {"a ghicit" if stored["predictie"]==order[0] else "nu a ghicit"}: a prezis soluția {stored["predictie"]+1}; lexicografic: {stored["predictie_lex"]+1}.'
        self.status.setText(message)
        self.actualizeaza_panou()
        for key in self.s.propuneri():
            result=QMessageBox.question(self,'Regulă hard posibilă',REGULI_TEXT[key]+f'?\n'
                f'{self.s.never[key]} marcaje „niciodată”; {self.s.excluderi[key]} alegeri care evită tiparul.\n'
                'Confirmarea elimină aceste soluții din întrebările viitoare.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No|QMessageBox.StandardButton.Cancel)
            if result!=QMessageBox.StandardButton.Cancel: self.s.regula(key,result==QMessageBox.StandardButton.Yes)
        self.actualizeaza_panou()

    def actualizeaza_panou(self):
        self.report.setPlainText(self.s.raport())
        self.plot.scores=self.s.scoruri()
        self.plot.update()
        self.history.clear()
        conflict={i for i,_ in self.s.contradictii}
        for ident,d in self.s.raspunsuri:
            q=Intrebare.din_dict(self.s.intrebari[d['intrebare_id']]['intrebare'])
            r=d['raspuns']
            answer=q.solutii[r['ordine'][0]].text if r.get('ordine') else r['tip']
            item=QListWidgetItem(f'#{ident} · {q.context.b:g} × {q.context.h:g} · {answer}'+(' — CONTRADICȚIE' if ident in conflict else ''))
            item.setData(Qt.ItemDataRole.UserRole,ident)
            self.history.addItem(item)
        cells=[(b,z) for b in (200,250,300,350,400,450,500,600) for z in ('camp','reazem')]
        if self.s.p.mod=='continua': cells=[(n,'continua') for n in range(self.s.p.deschideri_min,self.s.p.deschideri_max+1)]
        self.coverage.setRowCount(len(cells))
        self.coverage.setVerticalHeaderLabels([f'{b} deschideri' if z=='continua' else f'{b} mm / {z}' for b,z in cells])
        for row,(b,zona) in enumerate(cells):
            for col in range(3):
                count=self.s.generator.acoperire[(b,col,zona)]
                item=QTableWidgetItem(str(count))
                item.setBackground(QColor('#d8eee8') if count else QColor('#fff0ce'))
                self.coverage.setItem(row,col,item)

    def reantreneaza(self):
        self.s.reconstruieste()
        self.actualizeaza_panou()
        self.status.setText('Modelele au fost reconstruite din jurnal, cu trăsăturile curente.')

    def sesiune_noua(self):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self,'Generare în curs','Așteaptă terminarea generării înainte de a schimba sesiunea.')
            return
        try:
            p=Parametri(**json.loads(self.config_text.toPlainText()))
            p.valideaza()
        except (ValueError,TypeError) as exc:
            QMessageBox.warning(self,'Parametri invalizi',str(exc))
            return
        filename,_=QFileDialog.getSaveFileName(self,'Jurnal nou','','SQLite (*.sqlite)')
        if not filename: return
        if Path(filename).exists():
            QMessageBox.warning(self,'Jurnal existent','Alege un fișier nou pentru a păstra sesiunile precedente.')
            return
        from .sesiune import Sesiune
        try: new=Sesiune(filename,p,self.s.seed)
        except Exception as exc:
            QMessageBox.warning(self,'Sesiune nouă',str(exc))
            return
        self.s.jurnal.inchide()
        self.s=new
        self.q=None
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(1 if self.s.p.mod=='continua' else 0)
        self.mode.blockSignals(False)
        self.actualizeaza_panou()
        self.tabs.setCurrentIndex(0)
        self.urmatoarea()

    def schimba_mod_config(self):
        try:
            data=json.loads(self.config_text.toPlainText())
            data['mod']=self.mode.currentData()
            self.config_text.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
        except (ValueError,TypeError):
            QMessageBox.warning(self,'Parametri','Corectează JSON-ul înainte de a schimba modul.')

    def revizuieste(self,item):
        ident=item.data(Qt.ItemDataRole.UserRole)
        d=next(d for i,d in self.s.raspunsuri if i==ident)
        q=Intrebare.din_dict(self.s.intrebari[d['intrebare_id']]['intrebare'])
        labels=[f'{i+1}. {s.text} · As {s.As:.0f} · MRd {s.mrd:.1f}' for i,s in enumerate(q.solutii)]
        if hasattr(q.context,'campuri'):
            labels=[f'{i+1}. {s.familii} familii · {s.tranzitii} tranziții · {s.text}' for i,s in enumerate(q.solutii)]
        chosen,ok=QInputDialog.getItem(self,'Revizuiește alegerea',f'{q.context.b:g} × {q.context.h:g} mm, MEd {q.context.med:.1f} kNm',labels,0,False)
        if ok:
            self.s.revizuieste(ident,{'tip':'alegere','ordine':[labels.index(chosen)],'motive':['revizie'],'comentariu':'Revizuit din istoric','niciodata':[]})
            self.actualizeaza_panou()

    def exporta(self):
        folder=QFileDialog.getExistingDirectory(self,'Dosar pentru export')
        if folder:
            try:
                self.s.exporta(folder)
                QMessageBox.information(self,'Export','Regulile, modelul, parametrii și raportul au fost exportate.')
            except Exception as exc: QMessageBox.warning(self,'Export nereușit',str(exc))

    def closeEvent(self,event):
        self.closing=True
        if self.worker and self.worker.isRunning():
            self.worker.requestInterruption()
            self.worker.wait()
        self.s.jurnal.inchide()
        event.accept()
