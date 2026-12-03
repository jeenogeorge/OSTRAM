"""Paper tables and figures for an OSTRAM RDM run.

Reads a finished run folder and the settings in ``Paper_Analysis_Inputs.xlsx``
and writes the summary tables, robustness statistics, scenario-discovery
boxes and publication figures to ``<run>/diagnosis/paper/``.

Modules
-------
inputs    read and check Paper_Analysis_Inputs.xlsx
metrics   one cost and one emissions number per future, regret, satisficing
prim      Patient Rule Induction Method (PRIM), no extra dependency
tables    the summary tables (Table 3, Table 4, Tables S1-S3)
figures   the figures (Figures 2-4, S1-S2)
analysis  runs everything in order
"""
