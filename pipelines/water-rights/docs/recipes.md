# Recipes

```python
import pandas as pd
ids = {"wdid": str, "associated_wdid": str, "plan_wdid": str, "gnis_id": str, "priority_number": str}
net = pd.read_csv("data/processed/net-amounts.csv", dtype=ids)
tx = pd.read_csv("data/processed/transactions.csv", dtype=ids)
st = pd.read_csv("data/processed/structures.csv", dtype=ids)
```

**Priority order on one stream.** Seniority is compared within a division; sort by admin number, then order number.

```python
boulder = (net.merge(st[["wdid", "structure_name", "water_source"]], on="wdid")
              .query("water_source == 'BOULDER CREEK' and unit == 'cfs'")
              .sort_values(["admin_number", "order_number"]))
```

**Which rights are junior to a call?** A call by the right with admin number `A` curtails rights in the affected reach with a larger admin number (issue #96 will supply the calls).

```python
junior = net[(net.division == 1) & (net.admin_number > 20000.0)]
```

**Absolute vs. conditional, by use.** Never add cfs and AF.

```python
from water_rights.schema import decode_uses
net.assign(uses=net.decreed_uses.map(decode_uses)).groupby(["unit", "uses"])[
    ["net_absolute", "net_conditional"]].sum()
```

**A right's decree history.** Join the transactions to a net-amount right on the priority key.

```python
key = ["wdid", "admin_number", "order_number"]
history = net.loc[net.right_id == 1865373, key].merge(tx, on=key).sort_values("adjudication_date")
```

**Change-of-use and transfer cases.** `adjudication_type` codes are kept verbatim (no published legend); filter by code and read the case through `case_number_url`.

```python
changes = tx[tx.adjudication_type.fillna("").str.split(",").map(lambda c: "C" in c)]
```

**Trace a decree change between monthly snapshots.** Load two snapshot artifacts and diff on `right_id`.

```python
old, new = (pd.read_csv(p, dtype=ids).set_index("right_id") for p in ("old/net-amounts.csv", "new/net-amounts.csv"))
cols = ["net_absolute", "net_conditional"]
changed = old[cols].join(new[cols], lsuffix="_old", rsuffix="_new", how="outer")
changed = changed[(changed.filter(like="_old").values != changed.filter(like="_new").values).any(axis=1)]
```
