# Cotejo

Um programa para quem compra de fornecedores cujos portais não têm API. Ele lê uma planilha de itens, consulta estoque, preço e prazo em cada portal e põe as respostas lado a lado em uma planilha nova. **[Baixe para Windows](https://github.com/gustavodias-hash/cotejo/releases/latest)**; o modo demo não precisa de conta.

[English](README.md) · **Português**

[![Tests](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

![Lote de 25 itens consultado em dois fornecedores simulados](docs/screenshots/lookup-batch-desktop-light-pt.gif)

> Os fornecedores, os portais e os produtos deste repositório são fictícios.

## Teste a demo

No Windows de 64 bits, extraia o `.zip` baixado e rode isto na pasta dele:

```powershell
.\Cotejo.exe --demo
```

Ela abre dois sites de fornecedores no seu computador. A janela de arquivos já mostra planilhas de exemplo; comece pela `itens-reposicao.xlsx`.

O programa não é assinado, então o Windows pode mostrar um aviso. Para conferir que o `.zip` saiu deste repositório, use a [GitHub CLI](https://cli.github.com/) na pasta do download:

```powershell
gh attestation verify (Get-Item Cotejo-*-windows-x64.zip) -R gustavodias-hash/cotejo
```

## O que você recebe

- Busca por EAN-13, SKU ou descrição, de um item ou de um XLSX, XLS ou ODS inteiro
- Melhor preço e menor prazo entre os fornecedores com estoque, e uma [quantidade sugerida para compra](docs/DEVELOPMENT.md#order-quantity)
- Histórico das execuções, com os preços e estoques que mudaram desde a anterior
- Cotações e fichas técnicas em PDF, salvas ou impressas
- [Linha de comando](docs/DEVELOPMENT.md#command-line) para horários programados
- Interface e planilhas em português ou inglês

<table>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/lookup-batch-desktop-dark-pt.webp">
        <img src="docs/screenshots/lookup-batch-desktop-light-pt.webp" alt="Lote concluído, com a melhor oferta de cada item">
      </picture>
      <br><sub>Lote concluído</sub>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/history-desktop-dark-pt.webp">
        <img src="docs/screenshots/history-desktop-light-pt.webp" alt="Histórico das execuções, com as mudanças de preço e estoque">
      </picture>
      <br><sub>Histórico e mudanças</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/lookup-item-desktop-dark-pt.webp">
        <img src="docs/screenshots/lookup-item-desktop-light-pt.webp" alt="Ofertas de dois fornecedores para um item">
      </picture>
      <br><sub>Um item</sub>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/settings-desktop-dark-pt.webp">
        <img src="docs/screenshots/settings-desktop-light-pt.webp" alt="Configurações, com as contas dos fornecedores">
      </picture>
      <br><sub>Configurações</sub>
    </td>
  </tr>
</table>

## Como funciona

```mermaid
flowchart LR
    I["Planilha de itens"] --> C["Cotejo"]
    C <-->|"perfil A"| A["Portal do fornecedor A"]
    C <-->|"perfil B"| B["Portal do fornecedor B"]
    C --> O["Planilha com ofertas<br/>e mudanças"]
```

O Cotejo entra no portal, preenche a busca e lê a resposta por HTTPS, sem navegador.

- **Um perfil, e não código, para cada portal.** Caminhos, campos e seletores ficam em um arquivo JSON, conferido ao ser carregado. Um [fornecedor novo](docs/DEVELOPMENT.md#real-portals) não exige código novo.
- **Uma thread por fornecedor.** Cada um tem sua sessão e seu limite de requisições. Um lote de 200 itens foi [de 41 para 30 segundos](docs/performance.md).
- **Nenhum formulário repetido sem querer.** Uma página que falha é pedida de novo. Um formulário que pode já ter tido efeito não é, salvo se o perfil permitir.

Senhas salvas vão para o Gerenciador de Credenciais do Windows, e o programa não coleta dados. Use só em portais onde você tem conta e que permitem acesso automatizado.

## Desenvolvimento

Usa Python 3.14, PySide6 (Qt), Requests, pandas e openpyxl.

```bash
git clone https://github.com/gustavodias-hash/cotejo.git
cd cotejo
python -m pip install -r requirements.txt
python main.py --demo
```

Configurações, testes e build (em inglês): [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

Defini o produto e as regras, testei cada versão e decidi o que entrava. O código foi escrito com agentes de IA, principalmente o Claude Code.

## Licença

MIT © 2026 [Gustavo Abreu Dias](https://github.com/gustavodias-hash). O pacote para Windows também inclui Python, Qt e PySide6 (LGPLv3) e as bibliotecas do [requirements.txt](requirements.txt), cada um com a própria licença.
