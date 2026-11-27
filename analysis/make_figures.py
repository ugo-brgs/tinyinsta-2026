import os
import pandas as pd
import matplotlib.pyplot as plt

RAW = "raw"
FIG = "figures"
DUREE = 45 # durée d'une mesure des parties 2 et 3 (s)
CS = [1, 2, 4, 8, 16, 32, 64] # concurrence C
os.makedirs(FIG, exist_ok=True)


def reussies(df):
    return df[df["STATUS"] == 200]


# ---------- Figure 1a : temps serveur médian selon U et selon P ----------
serie_u = {"u100": 100, "base": 1000, "u10000": 10000} # P = 20, F = 20
serie_p = {"p10": 10, "u100": 20, "p100": 100, "p1000": 1000} # U = 100, F = 20

lignes = []
for facteur, serie in [("U", serie_u), ("P", serie_p)]:
    for jeu, valeur in serie.items():
        df = reussies(pd.read_csv(f"{RAW}/p1/{jeu}.csv"))
        lignes.append([facteur, valeur, jeu, df["SERVER_MS"].median(), df["LATENCY_MS"].median()])
fig1a = pd.DataFrame(lignes, columns=["facteur", "valeur", "jeu", "temps_serveur_median_ms", "latence_client_mediane_ms"])
fig1a.to_csv(f"{FIG}/fig1a.csv", index=False)

fig, (gauche, droite) = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
for ax, facteur, titre in [(gauche, "U", "Facteur U  (P = 20, F = 20)"),
                           (droite, "P", "Facteur P  (U = 100, F = 20)")]:
    d = fig1a[fig1a["facteur"] == facteur]
    ax.plot(d["valeur"], d["temps_serveur_median_ms"], marker="o")
    ax.set_xscale("log")
    ax.set_xticks(d["valeur"], [str(v) for v in d["valeur"]])
    ax.set_title(titre)
    ax.set_xlabel(facteur + " (échelle log)")
    ax.grid()
gauche.set_ylabel("Temps serveur médian (ms)")
gauche.set_ylim(0, fig1a["temps_serveur_median_ms"].max() * 1.3)
fig.suptitle("Fig. 1a — Temps serveur médian selon U et P (fixed1, une requête à la fois)")
plt.savefig(f"{FIG}/fig1a.png", dpi=150, bbox_inches="tight")
plt.close()


# ---------- Figure 1b : temps serveur et latence client selon F ----------
lignes = []
for f in range(5, 105, 5):
    df = reussies(pd.read_csv(f"{RAW}/p1/f{f:02d}.csv"))
    lignes.append([f, df["SERVER_MS"].median(), df["LATENCY_MS"].median()])
fig1b = pd.DataFrame(lignes, columns=["F", "temps_serveur_median_ms", "latence_client_mediane_ms"])
fig1b["difference_client_serveur_ms"] = fig1b["latence_client_mediane_ms"] - fig1b["temps_serveur_median_ms"]
fig1b.to_csv(f"{FIG}/fig1b.csv", index=False)

plt.figure(figsize=(8, 5))
plt.plot(fig1b["F"], fig1b["latence_client_mediane_ms"], marker="o", label="Latence client médiane")
plt.plot(fig1b["F"], fig1b["temps_serveur_median_ms"], marker="s", label="Temps serveur médian")
plt.ylim(bottom=0)
plt.title("Fig. 1b — Temps selon F\n(fixed1, une requête à la fois, U = 120, P = 20)")
plt.xlabel("F (nombre de comptes suivis)")
plt.ylabel("Temps (ms)")
plt.legend()
plt.grid()
plt.savefig(f"{FIG}/fig1b.png", dpi=150, bbox_inches="tight")
plt.close()


# ---------- Parties 2 et 3 : débit et latence pour chaque mesure ----------
def capacite(fichier, version, c):
    tout = pd.read_csv(fichier)
    df = reussies(tout)
    debit = len(df) / DUREE
    return {
        "version": version,
        "C": c,
        "debit_req_par_s": debit,
        "latence_mediane_ms": df["LATENCY_MS"].median(),
        "little_ms": c / debit * 1000, # loi de Little : latence ≈ C / débit
        "temps_serveur_median_ms": df["SERVER_MS"].median(),
        "instances_ayant_repondu": df["INSTANCE"].nunique(),
        "echecs": len(tout) - len(df),
    }


p2 = pd.DataFrame([capacite(f"{RAW}/p2/n{n}_c{c}.csv", f"fixed{n}", c) for n in [1, 2, 4] for c in CS])
p3 = pd.DataFrame([capacite(f"{RAW}/p3/n1t_c{c}.csv", "fixed1t", c) for c in CS])


def axe_c():
    plt.xscale("log", base=2)
    plt.xticks(CS, [str(c) for c in CS])
    plt.xlabel("C (utilisateurs Locust simultanés)")


# ---------- Figure 2a : débit selon C, une courbe par N ----------
p2[["version", "C", "debit_req_par_s", "instances_ayant_repondu", "echecs"]].to_csv(f"{FIG}/fig2a.csv", index=False)

plt.figure(figsize=(8, 5))
for version, d in p2.groupby("version"):
    plt.plot(d["C"], d["debit_req_par_s"], marker="o", label=f"{version} (N = {version[-1]})")
axe_c()
plt.ylim(bottom=0)
plt.title("Fig. 2a — Débit selon C\n(jeu base : U = 1000, P = 20, F = 20)")
plt.ylabel("Débit (requêtes réussies / s)")
plt.legend()
plt.grid()
plt.savefig(f"{FIG}/fig2a.png", dpi=150, bbox_inches="tight")
plt.close()


# ---------- Figure 2b : latence médiane et loi de Little ----------
p2[["version", "C", "latence_mediane_ms", "little_ms", "temps_serveur_median_ms"]].to_csv(f"{FIG}/fig2b.csv", index=False)

plt.figure(figsize=(8, 5))
for version, d in p2.groupby("version"):
    ligne = plt.plot(d["C"], d["latence_mediane_ms"], marker="o", label=f"{version} mesurée")[0]
    plt.plot(d["C"], d["little_ms"], linestyle="--", color=ligne.get_color(), label=f"{version} Little (C / débit)")
axe_c()
plt.yscale("log")
plt.title("Fig. 2b — Latence médiane et prédiction de Little\n(jeu base : U = 1000, P = 20, F = 20)")
plt.ylabel("Latence (ms, échelle log)")
plt.legend(fontsize=8)
plt.grid(which="both", alpha=0.4)
plt.savefig(f"{FIG}/fig2b.png", dpi=150, bbox_inches="tight")
plt.close()


# ---------- Figure 3 : débit avant / après correction (N = 1) ----------
avant = p2[p2["version"] == "fixed1"]
fig3 = pd.concat([avant, p3])
fig3[["version", "C", "debit_req_par_s", "latence_mediane_ms", "temps_serveur_median_ms", "echecs"]].to_csv(f"{FIG}/fig3.csv", index=False)

fig, (gauche, droite) = plt.subplots(1, 2, figsize=(12, 5))
for ax, colonne, titre in [(gauche, "debit_req_par_s", "Débit (requêtes réussies / s)"),
                           (droite, "latence_mediane_ms", "Latence médiane (ms, échelle log)")]:
    ax.plot(avant["C"], avant[colonne], marker="o", label="Avant : fixed1 (1 worker synchrone)")
    ax.plot(p3["C"], p3[colonne], marker="s", label="Après : fixed1t (1 worker, 8 threads)")
    ax.set_xscale("log", base=2)
    ax.set_xticks(CS, [str(c) for c in CS])
    ax.set_xlabel("C (utilisateurs Locust simultanés)")
    ax.set_ylabel(titre)
    ax.grid()
gauche.set_ylim(bottom=0)
droite.set_yscale("log")
gauche.legend()
fig.suptitle("Fig. 3 — Avant / après correction (N = 1, jeu base : U = 1000, P = 20, F = 20)")
plt.savefig(f"{FIG}/fig3.png", dpi=150, bbox_inches="tight")
plt.close()

print("Figures générées dans", FIG)