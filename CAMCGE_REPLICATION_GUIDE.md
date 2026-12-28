# CAMCGE replication guide

CGE-Core implements the Cameroon 1987 model of Condon, Dahl and Devarajan (1987). See [CAMCGE_VALIDATION_REPORT.md](CAMCGE_VALIDATION_REPORT.md) for the historical independent validation evidence. The installed model uses five complete CSV tables (`io`, `imat`, `wdist`, `xle`, `zz`) in `cge_core/models/camcge/data/`. The wage categories and macroeconomic constants follow the published replication, not a generic SAM model.

From a clean repository checkout with CGE-Core and its test dependencies installed:

```powershell
python validation/cam/make_data.py --help
python -m pytest tests/test_camcge.py -v
python validation/cam/replicate_base.py
python validation/cam/replicate_experiments.py
```

The scripts select an available solver automatically, or accept `--solver ipopt`. The data generator rewrites the bundled tables when invoked without `--help`; only run it when regeneration is intended. The base replication compares 98 published levels, the objective (191.7346), and the dropped current-account identity. The policy replication checks all three published experiments. Neither script writes a serialized model.

Do not treat past replication results as proof that a new revision passes. Run these checks for each release candidate.
