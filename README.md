<h1 align="center">
  <img style="height: 1em;" src="./public/icon.png" alt="logo" title="InfraKitchen">
  InfraKitchen
</h1>

<p align="center">
    <a href="https://opensource.org/licenses/Apache-2.0"><img alt="GitHub License" src="https://img.shields.io/badge/license-Apache%202.0-blue.svg"></a>
    <a href="https://github.com/electrolux-oss/infrakitchen/releases"><img alt="GitHub Release" src="https://img.shields.io/github/v/release/electrolux-oss/infrakitchen?logo=github"></a>
</p>

<p align="center">
    <a href="https://opensource.electrolux.one/infrakitchen/quick-start/">Getting Started</a> | <a href="https://opensource.electrolux.one/infrakitchen/concepts/overview/">Concepts</a> | <a href="https://opensource.electrolux.one/infrakitchen/guides/platform-engineer-guide/">User Guides</a> | <a href="https://opensource.electrolux.one/infrakitchen/architecture/">Architecture</a> | <a href="https://opensource.electrolux.one/infrakitchen/deployment/">Deployment</a> | <a href="https://opensource.electrolux.one/infrakitchen/faq/">FAQ</a>
</p>

## What is InfraKitchen?

[InfraKitchen](https://opensource.electrolux.one/infrakitchen/) is an open source Developer Platform that brings Platform Engineering practices to infrastructure management. Platform teams publish OpenTofu/Terraform templates, and developers use them to provision cloud resources through a web interface, with approvals, access control and an audit trail built in.

![InfraKitchen blueprint](./docs/images/ik-main.png)

### How it works

1. **Platform team publishes templates.** They import OpenTofu/Terraform modules from Git as versioned templates, such as a network, database or Kubernetes cluster. Together, these templates are your **golden path**: the recommended, pre-approved way to build things.
2. **Developer creates a resource.** A resource is a concrete piece of infrastructure built from a template. Developers pick a template and version, fill in the variables and save, with no CLI or direct cloud access needed. An optional dry run (plan) previews the changes.
3. **InfraKitchen applies it.** Once approved (if required), InfraKitchen runs the code against your cloud account and logs the change.
4. **Improvements roll out.** When the platform team releases a new template version, developers upgrade their resources to it, and the platform team can see which are still on older versions.

### Who is it for?

- **🧱 Platform, SRE and infrastructure teams** stop fulfilling tickets and maintain the golden path instead, using role-based permissions and approval gates to keep standards enforced.
- **👩‍💻 Developers** get self-service infrastructure in minutes, without deep infrastructure expertise or waiting on tickets.

### Features

| Category | Feature | Description |
| --- | --- | --- |
| Provisioning | **OpenTofu and Terraform** | Run either tool, depending on what your code needs |
|  | **Git integration** | GitHub, GitLab, Bitbucket and Azure DevOps for templates; Pull Requests with generated code on GitHub, Bitbucket and Azure DevOps |
|  | **Cloud integrations** | AWS, Azure, Google Cloud, MongoDB Atlas, Datadog and Cloudflare |
|  | **Secrets** | Use your cloud's secret manager or store your own, encrypted at rest |
|  | **Remote state** | State is kept in your own S3, Azure Storage, Google Cloud Storage or PostgreSQL |
| Control and security | **Authentication** | Sign in with GitHub, Google or Microsoft; service accounts and personal access tokens |
|  | **Governance** | Role-based permissions, approval flows, audit log and notifications |
| Operations | **Drift detection** | Scheduled checks flag changes made outside InfraKitchen |
|  | **FinOps** | Cloud costs by service, account and provider, with budgets |
|  | **Scalable workers** | Always-on workers, or Kubernetes workers started on demand |
|  | **Automation** | GraphQL API and scheduled applies |
|  | **AI agents** | AI agents manage infrastructure through an MCP server, within the user's permissions |
| Ownership | **Self-hosted** | Runs in your own environment; credentials and data stay with you |
|  | **No lock-in** | Code and state stay in your own Git repositories and storage, in standard OpenTofu/Terraform format |

## Getting started

1. Follow the [Quick Start](https://opensource.electrolux.one/infrakitchen/quick-start/) to run InfraKitchen locally and provision your first resource in about 10 minutes. You need Nix or Podman and git, and no cloud account.
2. Try the [example templates repository](https://github.com/electrolux-oss/infrakitchen-example-templates) for ready-to-use templates.
3. Explore the full [Documentation](https://opensource.electrolux.one/infrakitchen/).

## Moving from a hosted Terraform service?

- **Keep your code:** register the Git repository with your existing OpenTofu/Terraform modules, and InfraKitchen reads their variables and outputs.
- **Bring existing infrastructure:** import it into InfraKitchen's state with the standard OpenTofu/Terraform import command. This takes some manual steps; see the [FAQ](https://opensource.electrolux.one/infrakitchen/faq/).
- **Runs start in InfraKitchen:** from the UI, the API or a schedule. Git is where templates come from and, optionally, where generated code is published.
- **Production setup:** a backend, a scheduler and workers on top of PostgreSQL, with an [example Kubernetes manifest](https://opensource.electrolux.one/infrakitchen/deployment/). You operate and maintain the platform yourself.

## Community and contributing

- Found a bug or have a feature request? [Open an issue](https://github.com/electrolux-oss/infrakitchen/issues).
- Want to contribute? See the [Contributing guide](https://opensource.electrolux.one/infrakitchen/guides/contributing/) and the [Code of Conduct](./CODE_OF_CONDUCT.md).
- Security concerns: see [SECURITY.md](./SECURITY.md).
- ⭐️ Give the repository a star to stay informed about new features and updates.
