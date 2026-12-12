# Moving Hermes to an existing Linux phone

Start with a booting phone, a tested recovery route and access to a separate
computer. Check the exact board, release, architecture, libc, storage and memory.
Use the [Hermes installation guide](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/getting-started/installation.md)
for current runtime requirements. The example deployment used a hosted model.
Local inference has different memory and performance requirements.

1. Verify SSH host keys and a second access path before changing network settings.
   Keep a recovery login independent of the dashboard. USB charging alone does
   not demonstrate that a USB network interface is available.
2. Inventory the source revision, profiles, jobs, local changes, worktrees,
   external databases and tools. Record which jobs were paused. Create a private
   backup with the supported export tool, then separately cover omitted data.
   Verify hashes and restore into a scratch directory before replacing files.
3. Install the supported runtime as a non-root user. Rebuild native dependencies
   for the target architecture and libc. A package installed on glibc can still
   fail on musl. Validate each extension separately from the core model request.
4. Stop competing gateways and token consumers before a move. Authenticate
   privately on the new host. Use independent sign-ins if both hosts stay active.
   Verify the selected provider with a minimal tool-free request.
5. Review service account, paths, timezone, working directories and messaging
   destinations. Start integrations deliberately once the old instance is stopped.
   Resume only previously enabled jobs after verifying their prerequisites.
6. Check a real restart, network recovery and charging over time. Record boot ID
   and gateway restart counts separately. Monitor the age of the last successful
   backup and scratch restore. Budget growing job receipts separately from core
   configuration. Keep an encrypted off-device backup and test its recovery.

For rollback, stop the new instance before reactivating the old one. Restore
the previous configuration and verify credentials privately. Rotating tokens
may need a fresh sign-in. Never publish a live filesystem, chat database,
network profile, private key, token or device-specific recovery archive.
