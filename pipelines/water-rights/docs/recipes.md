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

**Transfer cases.** `adjudication_type_decoded` spells out DWR's codes. A transfer is a pair: `TF` (transfer from) on the structure the water leaves and `TT` (transfer to) on the one it moves to, in the same case and priority, linked by `associated_wdid`. In water district 6 (2026-12-09) all 346 `TF` rows carry an `associated_wdid`, and they match 375 `TT` rows this way (a transfer can split among several structures). `C` is *conditional*, not "change". Read the case through `case_number_url`.

```python
codes = tx.adjudication_type.fillna("").str.split(",")
transfers_out = tx[codes.map(lambda c: "TF" in c)]
key = ["case_number", "admin_number", "order_number"]
pairs = transfers_out.merge(tx[codes.map(lambda c: "TT" in c)], left_on=key + ["associated_wdid"],
                            right_on=key + ["wdid"], suffixes=("_from", "_to"))
abandoned = tx[codes.map(lambda c: "AB" in c)]
```

`plan_type_decoded` gives `augmenting` (`A`) or `replacing` (`R`) for a right's role in the augmentation plan at `plan_wdid`; it is null for `E`, `P` and `0`, which no published legend explains (see the data dictionary).

**Trace a decree change between monthly snapshots.** Load two snapshot artifacts and diff on `right_id`.

```python
old, new = (pd.read_csv(p, dtype=ids).set_index("right_id") for p in ("old/net-amounts.csv", "new/net-amounts.csv"))
cols = ["net_absolute", "net_conditional"]
changed = old[cols].join(new[cols], lsuffix="_old", rsuffix="_new", how="outer")
changed = changed[(changed.filter(like="_old").values != changed.filter(like="_new").values).any(axis=1)]
```
