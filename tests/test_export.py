import pytest

from sqlair.execution import Resultat
from sqlair.export import en_csv


def csv(colonnes, lignes, tronque=False):
    return en_csv(Resultat(colonnes, lignes, tronque, 0)).decode("utf-8-sig")


def test_format_pour_excel_francais():
    octets = en_csv(Resultat(["nom", "prix"], [("École", 12.5), (None, 3)], False, 0))
    assert octets.startswith(b"\xef\xbb\xbf")
    assert octets.decode("utf-8-sig") == "nom;prix\r\nÉcole;12,5\r\n;3\r\n"


def test_texte_contenant_le_separateur():
    assert csv(["a"], [('x;y "z"\nw',)]) == 'a\r\n"x;y ""z""\nw"\r\n'


@pytest.mark.parametrize("piege", ["=1+1", "+1", "-1", "@SUM(A1)", "\tx"])
def test_une_formule_devient_du_texte(piege):
    assert "'" + piege in csv(["a"], [(piege,)])
    assert "'" + piege in csv([piege], [])


def test_un_nombre_negatif_reste_un_nombre():
    assert csv(["a"], [(-5,), (-1.5,)]) == "a\r\n-5\r\n-1,5\r\n"


def test_export_limite_signale():
    assert "Export limité" in csv(["a"], [(1,)], tronque=True)
