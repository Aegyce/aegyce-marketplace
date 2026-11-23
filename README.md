# Aegyce Marketplace

[![English (current)](https://img.shields.io/badge/English-8C2F39?style=flat-square)](README.md)

Aegyce Marketplace distributes reusable components from Aegyce agents, with plugins grouped by agent. Components may include skills, MCP integrations, tools, and other capabilities supported by AI tools.

## Available plugins

### Aesy

[Aesy](https://github.com/Aegyce/agent-aesy) is Aegyce's general-purpose agent. When Requirement cannot find a specialized agent suited to the current task, it delegates the plan to Aesy for execution. Its reusable skills, MCP integrations, and tools are distributed in this marketplace as standalone capability packages; see its repository for detailed capabilities and components.

## Usage

1. Open the plugin marketplace settings in your AI tool, choose Add marketplace, and enter `https://github.com/Aegyce/aegyce-marketplace.git` as the source.

2. If a Git reference is required, use `main` and leave the sparse path empty.

3. Open Aegyce Marketplace and install the capability package you need, such as `Aesy:computer-technical-language`.

4. When the catalog changes, refresh the marketplace in your AI tool, then check installed plugins for updates.

These steps apply to AI tools that support this marketplace format; refer to your tool’s interface for the exact labels. Installing a plugin installs all of its components. You can choose and install each capability package separately.

## License

Original materials are licensed under [CC BY-NC 4.0](LICENSE). Commercial use requires [separate written permission](COMMERCIAL-LICENSE.md).
