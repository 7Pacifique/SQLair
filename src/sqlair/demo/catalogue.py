"""Données de référence de la démo. Noms et numéros sont fictifs."""

# catégorie -> (nom, prix d'achat, prix de vente, seuil d'alerte, quantité habituelle)
PRODUITS = {
    "Alimentation": [
        ("Riz parfumé 25 kg", 15_500, 18_500, 30, 6),
        ("Gari 5 kg", 1_900, 2_600, 40, 8),
        ("Huile végétale 5 L", 5_800, 7_200, 30, 5),
        ("Pâtes alimentaires, carton", 6_200, 7_800, 25, 4),
        ("Sucre 5 kg", 3_300, 4_100, 30, 5),
        ("Tomate concentrée, carton", 9_000, 11_500, 20, 3),
    ],
    "Boissons": [
        ("Eau minérale, pack de 6", 1_700, 2_300, 50, 10),
        ("Jus d'ananas, pack de 12", 4_600, 6_000, 30, 5),
        ("Jus de bissap, pack de 12", 4_000, 5_400, 25, 4),
        ("Café moulu 500 g", 2_600, 3_600, 20, 3),
    ],
    "Hygiène et entretien": [
        ("Savon de ménage, carton", 7_500, 9_600, 20, 3),
        ("Détergent 5 kg", 4_800, 6_300, 20, 3),
        ("Eau de Javel 5 L", 2_100, 3_000, 20, 4),
        ("Papier hygiénique, pack de 24", 4_300, 5_700, 20, 4),
    ],
    "Papeterie": [
        ("Ramette de papier A4", 2_700, 3_500, 40, 8),
        ("Cahier 200 pages, lot de 10", 3_200, 4_400, 30, 5),
        ("Stylo bleu, boîte de 50", 3_000, 4_500, 15, 2),
        ("Cartouche d'encre noire", 14_000, 19_000, 8, 1),
    ],
    "Équipement": [
        ("Ventilateur sur pied", 16_000, 22_500, 6, 1),
        ("Lampe solaire", 7_800, 11_500, 10, 2),
        ("Multiprise 6 prises", 3_100, 4_800, 12, 2),
        ("Bouilloire électrique", 7_000, 10_500, 6, 1),
    ],
}

# Au catalogue mais jamais vendu : fait exister la réponse à
# « quels produits n'ont jamais été vendus ? ».
PRODUIT_INVENDU = ("Équipement", ("Machine à café professionnelle", 185_000, 245_000, 1, 1))

# Ville -> poids : Cotonou concentre l'activité.
VILLES = {
    "Cotonou": 40, "Abomey-Calavi": 18, "Porto-Novo": 14, "Parakou": 10,
    "Bohicon": 7, "Ouidah": 5, "Natitingou": 3, "Djougou": 3,
}

PRENOMS = [
    "Afi", "Sènan", "Codjo", "Mahougnon", "Yasmine", "Fifamè", "Rachidi", "Gildas",
    "Bignon", "Nadège", "Ibrahim", "Sèna", "Koffi", "Aïcha", "Romaric", "Estelle",
]
NOMS = [
    "Hounsou", "Adjovi", "Dossou", "Ahouansou", "Zinsou", "Kpadonou", "Gbaguidi",
    "Agossou", "Sossa", "Tossou", "Alassane", "Bio", "Houngbo", "Akpovi",
]
ENTREPRISES = [
    "Supérette La Lagune", "Maquis Chez Tantie", "École Les Cocotiers", "Hôtel du Littoral",
    "Boutique Dantokpa Express", "Cabinet Horizon", "Restaurant Le Baobab",
    "Clinique Espérance", "Imprimerie du Plateau", "Cybercafé Connexion",
    "Alimentation Bonne Mère", "Pension Les Palmiers", "ONG Terre Verte", "Garage Central",
]
