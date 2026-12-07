---
description: Apply the approved items of iac-patch/ to your CloudFormation or Terraform code, then show the diff
argument-hint: "[output folder] [item numbers to apply, e.g. 1,3,4]"
---

Apply gaugeloom's proposed IaC changes: $ARGUMENTS

Follow SKILL.md step 5 exactly.

1. Find `<output folder>/iac-patch/changes.md` (folder named in the arguments, else `gaugeloom-out/`).
   If it does not exist, say that the design must run with `integration: existing_iac` and code
   generation approved, and stop.
2. Show the numbered **Added** and **Modified** items. If the arguments did not name items, ask which to
   apply and wait for the answer. Apply nothing that was not approved.
3. Apply only the approved items, in the repo's own file layout, naming and tag style as `changes.md`
   describes. Keep the `MadeUsing = gaugeloom` tag; never put the tool name anywhere else.
4. Show the diff. Suggest `terraform fmt` / `terraform validate` (or `cfn-lint`), and remind the user
   that they run plan and apply or deploy themselves. Never run plan, apply or deploy.
