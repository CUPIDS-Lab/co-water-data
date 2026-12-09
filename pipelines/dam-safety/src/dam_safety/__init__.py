"""Colorado DWR dam safety (issue #101).

Liberates the State Engineer's dam-safety inventory from the DWR REST API v2
(jurisdictional dams, non-jurisdictional dams, and livestock water tanks and
erosion-control dams back to 1941) and keeps dated, append-only snapshots of the
Socrata-only Active Design Review list (data.colorado.gov ``m6vb-k9fw``), a rolling
45-day window whose history is otherwise lost.

Owners, contacts, applicants, State staff and the livestock-tank application title
are never requested (GOVERNANCE.md §Personal information in public agency records).
"""
__version__ = "0.1.0"
