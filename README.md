# COSMATHIC — cloud handover, 25 Dec 2026

**Confidential authorised staging release candidate.** This is not the local
development application. Deployment configuration must retain information-only
behaviour with order execution disabled.

## Contents
- cosmathic_app.py — deployment-only application
- cosmathic_core.py — latest available core (16 Dec)
- cosmathic_brokers.py — latest available broker adapter (16 Dec)
- cosmathic_intelligence.py — standalone intelligence module
- requirements.txt — prior dependency pins plus pywebpush
- DEPLOYMENT.txt — instructions, validation and rollback
- SHA256SUMS.txt — checksums of the deliverable files

Disabled for this release only: QUADRANT, standard OI MAP, FEAR & GREED,
SPEEDOMETER. OI MAP ADVANCED is retained. The current private LAB and mobile
guards are unchanged. No research databases, credentials, tokens, local TLS
material, VAPID keys, environments, log files or development backups included.
The application's historical V9.0-dev22 title is unchanged; distinguish this
artifact by the dated filename and SHA256 checksums.

See DEPLOYMENT.txt before updating. This package is for the approved cloud
team only; not commissioned or validated for production deployment.
