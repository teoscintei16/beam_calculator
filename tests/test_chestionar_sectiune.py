import math
import pytest
from beam_calculator import armare as arm
from beam_calculator.chestionar.sectiune import Context, Parametri, evalueaza, genereaza
from beam_calculator.propunere.candidati import latime_necesara


def test_formule():
    p = Parametri(vibrare=0)
    cfg = arm.parseaza('3Ø20')
    ctx = Context(dc='DCL')
    s = evalueaza(ctx, cfg, p)
    assert latime_necesara(cfg[0], 8, p.reguli()) == 168
    assert s.d == 507
    assert s.As == pytest.approx(300*math.pi)
    x = s.As * (500/1.15) / (.8*300*(25/1.5))
    assert s.mrd == pytest.approx(s.As*(500/1.15)*(507-.4*x)*1e-6)
    assert s.rho == pytest.approx(s.As/(300*507))


def test_randuri_mixte_si_centroid():
    p = Parametri(diametre=[16, 20], max_bare=[4, 4, 4], max_randuri=2)
    ctx = Context(critic=False)
    pool = genereaza(ctx, p)
    assert any(len(s.cfg[0]) == 2 for s in pool)
    assert any(len(s.cfg) == 2 and len(s.cfg[1]) == 2 for s in pool)
    cfg = arm.parseaza('2Ø20 / 2Ø16')
    s = evalueaza(ctx, cfg, p)
    expected = 550 - (200*math.pi*43 + 128*math.pi*86)/(328*math.pi)
    assert s.d == pytest.approx(expected)
    assert all(s.xi <= p.xi_lim and s.rho <= p.rho_max[ctx.dc] and s.rezerva >= -1e-9 for s in pool)


def test_reject_invalid_geometry_and_rho():
    assert evalueaza(Context(b=150), arm.parseaza('6Ø32'), Parametri()) is None
    assert evalueaza(Context(), arm.parseaza('2Ø12'), Parametri()) is None
    with pytest.raises(ValueError):
        Parametri(carduri=2).valideaza()


def test_p100_limita_critica_si_diametru():
    p=Parametri()
    cfg=arm.parseaza('4Ø20 / 2Ø16')
    assert evalueaza(Context(critic=False),cfg,p) is not None
    assert evalueaza(Context(critic=True),cfg,p) is None
    assert evalueaza(Context(dc='DCM'),arm.parseaza('6Ø12'),p) is None
    assert Context(zona='camp',critic=False).sectiune(arm.parseaza('3Ø20'),p).rho_min == pytest.approx(.0026)


def test_enumerare_exhaustiva_trei_randuri_si_buget():
    from itertools import product
    p=Parametri(diametre=[14,16],max_bare=[2,2,2])
    ctx=Context(dc='DCL',b=300,h=900)
    rows=[((2,d),) for d in (14,16)]
    expected={cfg for n in (1,2,3) for cfg in product(rows,repeat=n) if evalueaza(ctx,cfg,p) is not None}
    actual={s.cfg for s in genereaza(ctx,p)}
    assert actual==expected
    assert any(len(cfg)==3 for cfg in actual)
    with pytest.raises(ValueError,match='bugetul explicit'):
        genereaza(ctx,Parametri(max_configuratii=1))
    with pytest.raises(RuntimeError,match='întreruptă'):
        genereaza(ctx,p,cancel=lambda:True)
