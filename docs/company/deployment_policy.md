# Deployment Policy

## Release Cadence
Teams deploy to production on a weekly cadence during the deploy window of 10:00 AM to
4:00 PM, Tuesday through Thursday. Deploying outside this window requires on-call lead
sign-off.

## Progressive Rollout
Production changes roll out as a canary to 10 percent of traffic first. If error rates
stay within budget for 30 minutes, the rollout proceeds to 100 percent automatically.

## Feature Flags
Risky or large changes must be placed behind a feature flag so they can be disabled
without a redeploy. Flags should be removed within 30 days of full rollout.

## Database Migrations
Schema migrations must be backward compatible and deployed separately from the code
that uses them, so a rollback of code never leaves the database in a broken state.
