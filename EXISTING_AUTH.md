# Existing-account demo sign-in (staged, not published)

Run the existing deployment entrypoint `main:app` unchanged. With no new configuration, the released demo continues unchanged.

Set `KEUKENHOF_AUTH_MODE=existing` and provide `KEUKENHOF_EXISTING_AUTH_JSON` as a **server-only secret environment variable**. Its JSON object maps the supported role slots (buyer, seller, admin) to objects with exactly the keys `login` and `verifier`. Example shape, with unusable placeholders:

```json
{"buyer":{"login":"AUTHORIZED_LOGIN","verifier":"NATIVE_STORED_VERIFIER"}}
```

Use a Keukenhof native round count / salt / digest verifier from the same user's existing account, after verifying they own that login and their real role matches the chosen slot. Never paste verifiers or passwords into Git, chat, shell history, or documentation. Do not populate unapproved slots. Duplicate and unsupported entries fail closed.

A binding grants access only to that distinct **existing synthetic actor**, with its current demo role and existing demo data, not the local profile, real catalog/orders, or a copied database. Users log in with their old login and password through the ordinary form. Their private address is not added to the hosted demo's users table or displayed as profile data. Public demo controls and explicit synthetic login are rejected in this mode; prior demo sessions are invalidated. A changed set of bindings requires sign-in again. Existing permissions for ordinary buyer, seller, and admin actions remain.

Switching code or configuration on a free ephemeral service can reset operational SQLite data even though these code changes do not mutate business rows. Check separately for existing Render-only changes or durable storage before redeploying. Do not restart or replace any database to activate this staging work without the agreed preservation plan.
