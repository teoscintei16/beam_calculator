import os
import subprocess
import sys
from beam_calculator.chestionar.sesiune import Sesiune


def test_help_unicode_si_export_cli(tmp_path):
    env={**os.environ,'PYTHONIOENCODING':'ascii'}
    result=subprocess.run([sys.executable,'-m','beam_calculator.chestionar','--help'],
                          env=env,capture_output=True,encoding='utf-8',timeout=15)
    assert result.returncode==0
    assert 'preferințelor' in result.stdout
    db=tmp_path/'a.sqlite'
    s=Sesiune(db)
    s.jurnal.inchide()
    result=subprocess.run([sys.executable,'-m','beam_calculator.chestionar','--jurnal',str(db),'--export',str(tmp_path/'out')],
                          capture_output=True,encoding='utf-8',timeout=15)
    assert result.returncode==0,result.stderr
    assert (tmp_path/'out'/'reguli_armare.json').exists()
