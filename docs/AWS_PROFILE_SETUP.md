# AWS profile setup (local, no credentials in the platform)

The platform stores only a **read-role reference name** for each AWS account (for example `prod-read`). This page
explains how to map that name to an AWS CLI profile on **your** machine. Credentials never enter the repository, the
database, the API container or the logs.

## 1. Create a read-only AWS CLI profile (on your machine)

Use your own IAM identity or SSO. Give the profile only the read actions discovery uses:

- `ec2:DescribeVpcs`, `ec2:DescribeSubnets`, `ec2:DescribeSecurityGroups`, `ec2:DescribeRouteTables`,
  `ec2:DescribeImages`, `ec2:DescribeInstances`, `ec2:DescribeKeyPairs`, `ec2:DescribeInstanceTypes`
- `iam:ListInstanceProfiles`

Then configure the profile with the AWS CLI, for example `aws configure --profile sbe-read`. The keys stay in your
AWS CLI files (`~/.aws/credentials`, `~/.aws/config`). Do not copy them anywhere else.

## 2. Write the mapping file (names only)

Create a JSON file **outside the repository**, for example `C:\sbe\aws-profiles.json`:

```json
{"profiles": {"prod-read": {"profile": "sbe-read"}}}
```

- The key (`prod-read`) is the read-role reference you type on the AWS account in the dashboard.
- The value (`sbe-read`) is the local AWS CLI profile name. No keys, no ARNs, no account numbers.

## 3. Point the local stack at the file

In the git-ignored `.env` at the repository root, add:

```
SBE_AWS_PROFILES_HOST_FILE=C:/sbe/aws-profiles.json
```

Use forward slashes. The file is mounted read-only into the API container at `/run/sbe/aws-profiles.json`. Then
recreate the API container (`docker compose up -d api`), or let the deploy loop do it on its next run.

## 4. Check the status

On the **Accounts** page, the "Local AWS profile" column should show **Mapped to a local profile (not checked
against AWS)** for that reference. Other states:

| Shown on the page | Meaning |
|---|---|
| No read role reference | The account has no reference yet. |
| Not mapped on this machine | The reference is not in the mapping file. |
| Profile mapping file cannot be read | The file is missing or not valid JSON in the expected shape. |

## What this does not do

- It does not read your credentials or call AWS. "Mapped" only means the name is in the file.
- A real connection check, and any live inventory from AWS, needs your approval first. It is not part of this step.
- The API container cannot see your `~/.aws` folder. It sees only the mapping file above.
