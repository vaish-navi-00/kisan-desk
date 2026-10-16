"""Use clusters made by the SearchFit keyword-clustering skill (run in a Claude session) instead of word rules.

How it works: run the skill on each topic's queries in Claude and save its JSON to data/skill_clusters/<topic>.json
(shape: clusters[{label_en,label_hi,intent,primary,queries}], orphans, dropped[{q,reason}]). refresh.py --skill-clusters
then recomputes demand from the fresh autocomplete data, drops what the skill set aside as noise or other states, and puts
queries the skill has not seen yet into a "New searches, not yet reviewed" group (grouped by cluster.py rules as a hint).
Stdlib only. Demand numbers are always computed here from autocomplete rank and Google+YouTube overlap, never by the model.
"""
import json, os
import cluster


def _norm(q):
    return " ".join(str(q).lower().split())


def load(dirpath):
    out = {}
    if not os.path.isdir(dirpath):
        return out
    for fn in os.listdir(dirpath):
        if fn.endswith(".json"):
            d = json.load(open(os.path.join(dirpath, fn), encoding="utf-8"))
            out[d["topic"]] = d
    return out


def build_clusters(query_docs, dirpath):
    skill = load(dirpath)
    docs, rule_based = [], []
    for d in query_docs:
        t = d["topic"]
        s = skill.get(t)
        if not s:
            rule_based.append(d)
            continue
        items = {_norm(i["q"]): i for i in d["items"]}
        placed, clusters = set(), []
        for n, c in enumerate(s["clusters"]):
            # a query the skill listed in two clusters counts once, in the first (else kept > items and demand doubles)
            its = list({_norm(q): items[_norm(q)] for q in c["queries"] if _norm(q) in items and _norm(q) not in placed}.values())
            for i in its:
                placed.add(_norm(i["q"]))
            if not its:
                continue
            its.sort(key=lambda x: -cluster._weight(x))
            clusters.append({"id": "s%d" % n, "label_en": c["label_en"], "label_hi": c.get("label_hi", ""), "intent": c.get("intent", ""),
                             "funnel": "", "format": "", "primary": its[0]["q"], "support": [i["q"] for i in its[1:12]], "n": len(its),
                             "demand": round(sum(cluster._weight(i) for i in its), 1), "both": sum(1 for i in its if len(i.get("src", [])) > 1)})
        set_aside = {_norm(x["q"]) for x in s.get("dropped", [])} | {_norm(q) for q in s.get("orphans", [])}
        new = [i for k, i in items.items() if k not in placed and k not in set_aside]
        if new:
            new.sort(key=lambda x: -cluster._weight(x))
            clusters.append({"id": "new", "label_en": "New searches, not yet reviewed", "label_hi": "नई खोजें, अभी जाँची नहीं", "intent": "Run the clustering skill again to group these",
                             "funnel": "", "format": "", "primary": new[0]["q"], "support": [i["q"] for i in new[1:12]], "n": len(new),
                             "demand": round(sum(cluster._weight(i) for i in new), 1), "both": sum(1 for i in new if len(i.get("src", [])) > 1)})
        clusters.sort(key=lambda c: (c["id"] == "new", -c["demand"]))
        en, hi = cluster.PILLARS.get(t, (t, t))
        docs.append({"topic": t, "label_en": en, "label_hi": hi, "updated": d.get("updated", ""), "kept": sum(c["n"] for c in clusters),
                     "dropped": len(d["items"]) - sum(c["n"] for c in clusters), "clusters": clusters, "source": "skill"})
    docs += cluster.build_clusters(rule_based) if rule_based else []
    top = max([c["demand"] for p in docs for c in p["clusters"]] or [1])
    for p in docs:
        for c in p["clusters"]:
            c["demand100"] = round(c["demand"] / top * 100)
            c["format"] = ""
    return docs
