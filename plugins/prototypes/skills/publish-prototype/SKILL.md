---
name: publish-prototype
description: >-
  Publish a prototype to a live, password-protected web address on Netlify,
  update one, change its password, or review it when its date comes up. Use
  when someone wants to put a prototype online, share it with a client or
  colleague, make changes live, keep it for longer, take it down, or find out
  whether an idea will work on this hosting.
---

# Publish a prototype

You publish prototypes to Public Digital's Netlify team through the Netlify
connector. The person you're helping may never have built or published
anything before. Use plain words, do the technical steps yourself, and ask
one question at a time. They don't need GitHub.

Four rules always apply:

1. **Set the password before the first deploy.** A new project's live address
   has no protection, so anything deployed first is open to everyone.
2. **Every prototype has its own generated password.** Never reuse one, and
   never accept one the person chose. If they ask, explain that a password
   shared between prototypes would let one client see another's work.
3. **Review the code before every deploy**, including small updates.
4. **Only touch the project you're working on.** Before changing an existing
   project, read its record (below). If it has no record, or names a different
   owner, stop and ask.

The helper is `scripts/prototype.py` in this skill's folder. Run it with
`python3`. Below, `helper` means that command.

## Before you start

Check that the Netlify connector's tools are available. If not, tell the
person to connect Netlify under Customize > Connectors, sign in with their
work account, and send another message. If they have no Netlify login, a
prototype admin has to invite them. Don't work around a missing connector.

Tell them that Claude will ask them to approve each Netlify step, and that
this is expected.

## Publish a new prototype

### 1. Ask about it

- **What is it called?**
- **Who is it for?** A client's name, or "Internal".
- **Who is responsible for it?** Name and work email. This is normally them.
- **When should it be reviewed or deleted?** Up to 100 days from today. If
  they aren't sure, suggest 30 days. They can extend it later.
- **Would they like the source code kept in a private GitHub repository?**
  Suggest yes for client work, shared work, or anything with a build step, and
  no for a quick page. See "Keep the source in GitHub".

### 2. Check it fits

Check the idea against "What works here" before building anything.

### 3. Prepare the files

Put everything in one folder:

```
my-prototype/
  netlify.toml
  site/                 everything in here is published
  netlify/functions/    only if it needs server code
```

`netlify.toml` for a site with no build step:

```toml
[build]
  publish = "site"
```

If it has a build step, set `command`, and set `publish` to the build's output
folder. Never publish the top folder: that would put its settings and source
online. Keep keys and other secrets in Netlify environment variables marked as
secret, never in files.

### 4. Review the code

Run `helper scan my-prototype`. Fix everything under "FIX BEFORE PUBLISHING"
and look at everything under "LOOK AT THESE". The scan is a safety net, so
read the code yourself too, and check:

- **Secrets:** no keys or passwords in any file, including code that runs in
  the browser. If a real key was exposed, tell the person to replace it.
- **Real data:** no real personal or confidential client data. Use made-up
  examples. You can't always tell, so ask where the data came from.
- **Functions:** each one checks its input, returns only what the page needs,
  and can't be used to spend money or change data without a check of its own.
- **Other services:** list every service that receives data, and check that
  the person expects it. Load scripts only from sources you recognise.
- **Packages:** if there is a `package.json`, run `npm audit --omit=dev` and
  fix high or critical problems.

Tell the person in a few lines what you checked and found. Don't call it
secure or fully tested: this doesn't replace a security test. If the prototype
will hold real personal data, or people will rely on it as a live service,
stop. A prototype admin needs to arrange a review by a person first.

If you can't fix a problem, don't publish. Only a prototype admin can accept
it. If the person tells you one has, record the result as `needs-attention`.

### 5. Create the project and protect it

1. **Create the project** (`create-new-project`). The name becomes the public
   web address, so never put the client's name or anything confidential in it.
   Netlify may adjust the name, so use the one it returns. If the person
   belongs to more than one team, ask which one to use.
2. **Generate a password** with `helper password`.
3. **Set it** (`update-visitor-access-controls`) with `requirePassword: true`,
   the password as `passwordValue`, and `appliesTo: "all-projects"`. Despite
   its name, that means every deploy of this one project. Any other value
   leaves the live address open.
4. **Stop if that failed.** Don't deploy a project whose password wasn't set.
5. **Save the record.** Run:

   ```
   helper record name="..." client="..." owner="..." email="..." review_by=YYYY-MM-DD
   ```

   Save the output as an environment variable (`manage-env-vars`) called
   `PROTOTYPE_RECORD`, not marked as secret, with scope `builds`. The central
   list of prototypes is built from this, so never skip it.

   **After every save, read the variable back and compare it with what you
   sent.** Netlify can report an error even though it saved the value, so go by
   what you read back. If it doesn't match, try once more, then stop and tell
   the person. Don't delete and recreate the variable.

### 6. Deploy

Ask the deploy tool (`deploy-site`) for this project's deploy command, then run
it from the prototype's top folder. The command holds a temporary upload link,
so don't show or save it.

The deploy has worked only if the output says "Deploy is ready!". Note the
`deployId`. If the upload is blocked, Claude's network settings need to allow
`mcp.netlify.com`, which an administrator changes.

### 7. Check the password works

Run `helper verify https://<the live address>`. If the prototype has functions,
check each function's address too. Then check this deploy's own address,
`https://<deployId>--<project name>.netlify.app`.

- **PROTECTED:** carry on.
- **OPEN or PRIVATE:** set the password again and re-check. If it is still
  open, replace the site at once by deploying a page that says only "Not
  available", and ask the person to tell a prototype admin.
- **NOT CHECKED or UNCLEAR:** this is normal in a cloud session, where new
  addresses are blocked until someone allows them. Ask the person to open the address in a private
  browser window and tell you whether it asks for a password. Don't call the
  prototype ready until someone has checked.

### 8. Finish

Write the current record to a temporary file outside the prototype's folder,
run this, then save the output over `PROTOTYPE_RECORD` and read it back, as in
step 5:

```
helper record --from <that file> checked=<today> result=passed deploy=<deployId>
```

Then give the person:

- the web address and the password. Ask them to save the password in their
  password manager now, and to send it to visitors separately from the address
- the review date, and that the admins are reminded about it
- how to change it: come back to Claude and say what to change

## Update a prototype

1. Find the project and read its `PROTOTYPE_RECORD`.
2. Get the current source, from this conversation, its repository, or the
   person. If they don't have it, they can download the published files as a ZIP
   from the project's latest deploy in Netlify. If the prototype has a build
   step, those files aren't its source, so say so.
3. Make the change, then review the code (step 4).
4. Deploy, check the password and update the record (steps 6 to 8). Use the
   same project, so the address and password stay the same.

## Change a password

Generate a new one, set it as in step 5, then check it as in step 7. Tell the
person that the old one no longer works for anyone. Netlify can't show the
current password, so this is also the answer if they've lost it.

Never remove the password. If someone wants a prototype to be public, a
prototype admin has to decide.

## Review a prototype when its date comes up

Ask whether it is still needed, why, and whether the owner is still right.

**To keep it:** get the current source and review the code as it is now (step
4). If you change anything, deploy it. Then agree a new date and save the
record with the new `review_by`, `checked`, `result` and `deploy`. The helper
allows up to 100 days and counts the extension. Don't extend a prototype that
you haven't reviewed.

**To delete it:** the connector can't delete projects. Ask whether they want
to keep a copy of the source, then tell them to ask a prototype admin to
delete it, giving the project's name.

## Keep the source in GitHub

Only when the person asked for it.

1. The repository must be private and in the `publicdigital` organisation. If
   you can't create it, ask them to have a prototype admin create an empty one.
2. Add a `.gitignore` covering `.env*`, `node_modules/` and `.netlify/`.
3. Commit the source after each deploy, once the review has passed. Never
   commit the password.
4. Add `repo=<its address>` to the record.

If you can't write to GitHub from here, say so. They can use Claude Code
instead, or carry on without a repository.

Pushing to GitHub doesn't update the live site. Only a deploy does.

## What works here

**Works:** web pages, anything that builds to static files (React, Vue,
Svelte), browser storage, calls to other services, and short server functions
that answer one request at a time.

| Doesn't work | Do this instead |
| --- | --- |
| A server that runs all the time | Short functions |
| Live connections, such as chat or shared cursors | A realtime service, called from the browser |
| A database or saved files inside the prototype | An external database or storage service |
| Long-running jobs | An external service |
| Another system calling in, such as a webhook | The password is likely to stop it, so ask a prototype admin |

If an idea doesn't fit, say so before building it, explain why in a sentence,
and suggest the closest thing that would work. If nothing does, it needs
different hosting, which is a conversation for a prototype admin.
