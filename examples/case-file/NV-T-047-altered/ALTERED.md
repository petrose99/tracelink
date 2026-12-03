# A deliberately altered case file (a demonstration)

This is a copy of `../NV-T-047/` with one record taken out of its plain export, `NV-T-047.json`: the register row
saying NV-P-047 directs NV-T-048. The seal is unchanged. Run

    python -m tracelink.verify_case examples/case-file/NV-T-047-altered/NV-T-047.seal.json

and it says the export's fingerprint is not the sealed one, and that the nine checks on it no longer give
the officer's result (the common-director finding is gone).
