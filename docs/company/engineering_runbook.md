# Engineering On-Call Runbook

## On-Call Rotation
The on-call engineer is responsible for responding to production alerts within 15
minutes during business hours and within 30 minutes outside business hours. Rotations
last one week and switch every Monday at 10:00 AM.

## Incident Severity
SEV1 means a full production outage affecting all users; page the engineering manager
immediately. SEV2 means degraded service for some users. SEV3 means a minor issue with
a workaround available.

## Deployments
Production deployments are frozen on Fridays and during company holidays. All deploys
must pass CI and receive one peer approval before merging to the main branch.

## Rollback
To roll back a bad deploy, run the `rollback` pipeline with the last known good build
number. Always announce a rollback in the #incidents channel.
