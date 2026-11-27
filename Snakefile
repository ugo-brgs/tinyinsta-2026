LOCUST = "python -m locust -f bench/locustfile.py --headless --only-summary --exit-code-on-error 0"
JEUX = ["u100", "base", "u10000", "p10", "p100", "p1000"] + [f"f{f:02d}" for f in range(5, 105, 5)]
NS = [1, 2, 4]
CS = [1, 2, 4, 8, 16, 32, 64]


rule all:
    input: "figures/fig3.png"


# Partie 1
rule partie1:
    output: expand("raw/p1/{jeu}.csv", jeu=JEUX)
    shell: r"""
        set -e
        URL=$(gcloud app versions describe fixed1 --service default --format='value(versionUrl)')
        gcloud app versions start fixed1 --quiet
        trap 'gcloud app versions stop fixed1 --quiet' EXIT
        TINY_PREFIX=base TINY_USERS=1000 TINY_LOG=raw/warmup/p1.csv {LOCUST} -u 1 -r 1 -t 10s --host $URL
        for jeu in {JEUX}; do
            case $jeu in base) u=1000;; u10000) u=10000;; f*) u=120;; *) u=100;; esac
            TINY_PREFIX=$jeu TINY_USERS=$u TINY_LOG=raw/p1/$jeu.csv {LOCUST} -u 1 -r 1 -t 30s --host $URL
        done
    """


# Partie 2
rule partie2:
    output: expand("raw/p2/n{n}_c{c}.csv", n=NS, c=CS)
    shell: r"""
        set -e
        trap 'gcloud app versions stop fixed1 fixed2 fixed4 --quiet' EXIT
        for n in {NS}; do
            URL=$(gcloud app versions describe fixed$n --service default --format='value(versionUrl)')
            gcloud app versions start fixed$n --quiet
            TINY_PREFIX=base TINY_USERS=1000 TINY_LOG=raw/warmup/p2_n$n.csv {LOCUST} -u $((8*n)) -r $((8*n)) -t 15s --host $URL
            for c in {CS}; do
                TINY_PREFIX=base TINY_USERS=1000 TINY_LOG=raw/p2/n${{n}}_c$c.csv {LOCUST} -u $c -r $c -t 45s --host $URL
            done
            gcloud app versions stop fixed$n --quiet
        done
    """


# Partie 3
rule partie3:
    output: expand("raw/p3/n1t_c{c}.csv", c=CS)
    shell: r"""
        set -e
        URL=$(gcloud app versions describe fixed1t --service default --format='value(versionUrl)')
        gcloud app versions start fixed1t --quiet
        trap 'gcloud app versions stop fixed1t --quiet' EXIT
        TINY_PREFIX=base TINY_USERS=1000 TINY_LOG=raw/warmup/p3.csv {LOCUST} -u 8 -r 8 -t 15s --host $URL
        for c in {CS}; do
            TINY_PREFIX=base TINY_USERS=1000 TINY_LOG=raw/p3/n1t_c$c.csv {LOCUST} -u $c -r $c -t 45s --host $URL
        done
    """


rule figures:
    input: rules.partie1.output, rules.partie2.output, rules.partie3.output
    output: expand("figures/fig{f}.png", f=["1a", "1b", "2a", "2b", "3"])
    shell: "python analysis/make_figures.py"


rule nettoyage:
    shell: r"""
        gcloud app versions delete fixed1 fixed2 fixed4 fixed1t --service default --quiet || true
        gcloud services enable firestore.googleapis.com
        gcloud firestore bulk-delete --collection-ids=Post,User --quiet
    """
