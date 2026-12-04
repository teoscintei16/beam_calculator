import argparse
import json
import sys
from pathlib import Path
from .sectiune import Parametri


def main():
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'): stream.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description='Chestionarul preferințelor de armare')
    parser.add_argument('--jurnal',type=Path)
    parser.add_argument('--mod',choices=['sectiune','continua'],help='Tipul sesiunii; implicit secțiune, sau cel salvat în jurnal')
    parser.add_argument('--config',type=Path,help='JSON Parametri; numai pentru un jurnal nou')
    parser.add_argument('--seed',type=int,default=2026)
    parser.add_argument('--export',type=Path,help='Exportă o sesiune existentă, fără interfață')
    args=parser.parse_args()
    p=Parametri(**json.loads(args.config.read_text(encoding='utf-8'))) if args.config else Parametri()
    if args.mod: p.mod=args.mod
    if args.jurnal is None:
        args.jurnal=Path.home()/'.beam_calculator'/('chestionar_continua.sqlite' if p.mod=='continua' else 'chestionar.sqlite')
    if args.config and args.jurnal.exists(): parser.error('--config cere un jurnal nou; parametrii existenți sunt fixați')
    if args.export and not args.jurnal.exists(): parser.error('Jurnalul pentru export nu există')
    p.valideaza()
    args.jurnal.parent.mkdir(parents=True,exist_ok=True)
    from .sesiune import Sesiune
    try: s=Sesiune(args.jurnal,p,args.seed)
    except RuntimeError as exc:
        if args.export: parser.error(str(exc))
        from PySide6.QtWidgets import QApplication, QMessageBox
        app=QApplication.instance() or QApplication(sys.argv[:1])
        QMessageBox.warning(None,'Chestionar',str(exc))
        return
    if args.mod and s.p.mod!=args.mod:
        s.jurnal.inchide()
        parser.error('Modul cerut diferă de modul jurnalului existent; folosește un jurnal nou.')
    if args.export:
        s.exporta(args.export)
        s.jurnal.inchide()
        return
    from PySide6.QtWidgets import QApplication
    from .gui import Fereastra
    app=QApplication.instance() or QApplication(sys.argv[:1])
    window=Fereastra(s)
    window.show()
    app.exec()


if __name__=='__main__': main()
