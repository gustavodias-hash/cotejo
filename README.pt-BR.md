# Cotejo

Um programa que consulta estoque, preço e prazo de uma planilha de itens em portais de fornecedores que não têm API.

[English](README.md) · **Português**

[![Tests](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**[Baixar para Windows](https://github.com/gustavodias-hash/cotejo/releases/latest)**, com um modo demo que não precisa de conta

![Lote de 25 itens consultado em dois fornecedores simulados](docs/screenshots/lookup-batch-desktop-light-pt.gif)

> Os fornecedores, os portais e os produtos deste repositório são fictícios.

Alguns fornecedores só mostram estoque e preço no site, atrás de um login, um produto por vez. O Cotejo lê uma planilha de itens, busca cada um nos portais que você escolher e põe as respostas lado a lado em uma planilha nova. A interface é em português e em inglês.

**Stack:** Python, PySide6 (Qt), Requests, pandas, openpyxl e PyInstaller.

## Experimente

No Windows de 64 bits, baixe o `.zip` da [última release](https://github.com/gustavodias-hash/cotejo/releases/latest), extraia e rode isto em um terminal aberto na pasta dele:

```powershell
.\Cotejo.exe --demo
```

O programa não é assinado, então o Windows pode mostrar um aviso na primeira vez. Para conferir que o `.zip` foi gerado por este repositório, rode isto na pasta do download, com a [GitHub CLI](https://cli.github.com/):

```powershell
gh attestation verify (Get-Item Cotejo-*-windows-x64.zip) -R gustavodias-hash/cotejo
```

O modo demo abre dois sites de fornecedores no seu próprio computador. A janela de arquivos já abre em uma pasta com planilhas de exemplo; comece pela `itens-reposicao.xlsx`. O programa segue o idioma do sistema, e os botões EN e PT no topo trocam a qualquer momento. Para rodar pelo código-fonte, veja [Desenvolvimento](#desenvolvimento).

## Recursos

- Busca por EAN-13 ou SKU e, se não achar, pela descrição, de um item ou de um arquivo XLSX, XLS ou ODS inteiro
- Melhor preço e menor prazo entre os fornecedores que têm o item em estoque
- Quantidade sugerida para compra, quando a planilha tem estoque atual, estoque mínimo e consumo diário
- Histórico das execuções, com os preços e estoques que mudaram desde a anterior
- Cotações e fichas técnicas em PDF, salvas em uma pasta ou com a primeira página enviada à impressora
- Linha de comando para rodar em horários programados
- Interface, planilhas e demo em português ou em inglês, com temas claro e escuro

## Telas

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

O Cotejo entra em cada portal, preenche o formulário de busca e lê a resposta por requisições HTTPS diretas, então não é preciso instalar um navegador. Cada portal é descrito por um perfil JSON com caminhos, campos e seletores. Quando você interrompe um lote, ele termina a etapa atual e guarda os itens já respondidos.

### Quantidade sugerida

```text
ponto de reposição  = consumo diário × prazo + estoque mínimo
quantidade sugerida = ponto de reposição + consumo diário × 30 − estoque atual
```

O prazo é o do fornecedor com o melhor preço, e nada é sugerido enquanto o estoque está acima do ponto de reposição. Com 12 unidades em estoque, mínimo de 20, consumo de 4 por dia e prazo de 5 dias, o ponto de reposição é 4 × 5 + 20 = 40 e a sugestão é 40 + 4 × 30 − 12 = 148 unidades.

### Linha de comando

```bash
python -m cotejo batch --demo --input demo/samples/pt-BR/itens-reposicao.xlsx --output output/resultado.xlsx
```

O código de saída é 0 quando o lote termina, 1 quando falha, 2 quando um argumento ou configuração está errado e 130 quando é interrompido. `--lang pt-BR` ou `--lang en` define o idioma das mensagens e da planilha.

### Portais reais

Copie o [.env.example](.env.example) para `.env` com o endereço e a conta do portal, e descreva as páginas dele em um arquivo na pasta `profiles/`. O [passo a passo](docs/DEVELOPMENT.md#create-a-portal-profile), em inglês, cobre os dois. Use só portais em que você tem conta e cujos termos permitem acesso automatizado. Para imprimir, é preciso Windows e [SumatraPDF](https://www.sumatrapdfreader.org/).

## Decisões técnicas

- **Perfis em vez de código.** Tudo o que é próprio de um portal fica no arquivo JSON dele, conferido ao ser carregado, então um fornecedor novo não exige código novo.
- **Uma thread por fornecedor.** Os fornecedores respondem ao mesmo tempo, e cada um mantém a própria sessão e o próprio limite de requisições. Em um lote de 200 itens, o tempo caiu de 41 para 30 segundos.
- **Nenhum formulário enviado duas vezes sem querer.** Uma página que falha é pedida de novo, mas um formulário que pode já ter tido efeito não é, a não ser que o perfil diga que repetir não faz mal.
- **Células da tabela dentro do Qt.** Um lote pode ter milhares de linhas. Com 5.000 itens, a maior pausa da janela caiu de 710 para 139 ms.
- **Senhas no cofre do sistema.** No Windows, elas vão para o Gerenciador de Credenciais, e nunca para o registro ou para um arquivo do programa.

As medições estão em [docs/performance.md](docs/performance.md), em inglês.

## Qualidade

- **Testes:** a cada push, o CI roda lotes inteiros nos portais simulados, no Windows e no Linux, e confere a interface, os tipos, o estilo e as dependências.
- **Segurança:** portais só por HTTPS, limite de tamanho para cada página e arquivo, e releases que podem ser rastreadas até este repositório.
- **Privacidade:** o Cotejo não coleta nem envia dados ao autor.

## Desenvolvimento

Com Python 3.14:

```bash
git clone https://github.com/gustavodias-hash/cotejo.git
cd cotejo
python -m pip install -r requirements.txt
python main.py --demo
```

As configurações, os testes, a estrutura do projeto e o build estão em [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md), em inglês.

## Como foi feito

Eu desenhei a ferramenta e defini as regras dela. O código foi escrito com agentes de IA, principalmente o Claude Code, e eu revisei cada mudança.

## Licença

MIT © 2026 [Gustavo Abreu Dias](https://github.com/gustavodias-hash). O pacote para Windows também inclui Python, Qt e PySide6 (LGPLv3) e as bibliotecas do [requirements.txt](requirements.txt), cada um com a própria licença.
