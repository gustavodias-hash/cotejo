# Cotejo

O Cotejo consulta estoque, preço e prazo de uma planilha de itens em portais de fornecedores que não têm API.

[English](README.md) · **Português**

[![Tests](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml/badge.svg)](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

![Lote de 25 itens consultado em dois fornecedores simulados](docs/screenshots/lookup-batch-desktop-light.gif)

> Os fornecedores, os portais e os produtos deste repositório são fictícios.

Alguns fornecedores só mostram estoque e preço no site, atrás de um login, um produto por vez. O Cotejo lê uma planilha de itens, busca cada um nos portais que você escolher e põe as respostas lado a lado em uma planilha nova. A interface é em português.

## Experimente

No Windows de 64 bits, baixe o `.zip` da [última release](https://github.com/gustavodias-hash/cotejo/releases/latest), extraia e rode isto em um terminal aberto na pasta dele:

```powershell
.\Cotejo.exe --demo
```

O programa não é assinado, então o Windows pode mostrar um aviso na primeira vez. Para conferir que o `.zip` foi gerado por este repositório, use a [GitHub CLI](https://cli.github.com/) na pasta do download:

```powershell
gh attestation verify (Get-Item Cotejo-*-windows-x64.zip) -R gustavodias-hash/cotejo
```

Para rodar pelo código-fonte, com Python 3.14:

```bash
git clone https://github.com/gustavodias-hash/cotejo.git
cd cotejo
python -m pip install -r requirements.txt
python main.py --demo
```

O modo demo abre dois sites de fornecedores no seu próprio computador e não precisa de conta. A janela de arquivos já abre em uma pasta com planilhas de exemplo; comece pela `itens-reposicao.xlsx`.

## Recursos

- Busca por EAN-13 ou SKU e, se não achar, pela descrição, de um item ou de um arquivo XLSX, XLS ou ODS inteiro
- Melhor preço e menor prazo entre os fornecedores que têm o item em estoque
- Quantidade sugerida para compra, quando a planilha tem estoque atual, estoque mínimo e consumo diário
- Histórico das execuções, com os preços e estoques que mudaram desde a anterior
- Cotações e fichas técnicas em PDF, salvas em uma pasta ou com a primeira página enviada à impressora
- Linha de comando para rodar em horários programados

## Telas

![Lote concluído, com a melhor oferta de cada item](docs/screenshots/lookup-batch-desktop-light.webp)

![Ofertas de dois fornecedores para um item, no tema escuro](docs/screenshots/lookup-item-desktop-dark.webp)

## Como funciona

O Cotejo acessa os portais por requisições HTTPS diretas e preenche os formulários deles, sem precisar de navegador. Cada portal é descrito por um perfil JSON com caminhos, campos e seletores, então um fornecedor novo não exige código novo. Uma página que falha é pedida de novo, mas um formulário que pode já ter tido efeito não é enviado duas vezes. Todas as requisições a um portal dividem o mesmo limite de velocidade. Quando você interrompe um lote, ele termina a etapa atual e guarda os itens já respondidos.

## Quantidade sugerida

```text
ponto de reposição  = consumo diário × prazo + estoque mínimo
quantidade sugerida = ponto de reposição + consumo diário × 30 − estoque atual
```

O prazo é o do fornecedor com o melhor preço, e nada é sugerido enquanto o estoque está acima do ponto de reposição. Com 12 unidades em estoque, mínimo de 20, consumo de 4 por dia e prazo de 5 dias, o ponto de reposição é 4 × 5 + 20 = 40 e a sugestão é 40 + 4 × 30 − 12 = 148 unidades.

## Modo sem interface

```bash
python -m cotejo batch --demo --input demo/samples/itens-reposicao.xlsx --output output/resultado.xlsx
```

O código de saída é 0 quando o lote termina, 1 quando falha, 2 quando um argumento ou configuração está errado e 130 quando é interrompido.

## Configuração

Para usar um portal real, copie o [.env.example](.env.example) para `.env` com o endereço e a conta, e descreva as páginas dele em um arquivo na pasta `profiles/`. As variáveis, as seções do perfil e o passo a passo estão em [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#configuration), em inglês. Para imprimir, é preciso Windows e [SumatraPDF](https://www.sumatrapdfreader.org/).

O Cotejo não coleta nem envia dados ao autor, e as senhas ficam no Gerenciador de Credenciais do Windows ou no arquivo `.env` do seu próprio computador.

## Desenvolvimento

O CI roda os testes no Windows e no Ubuntu, incluindo lotes inteiros nos portais simulados. A estrutura do projeto, as verificações e o build estão em [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Como foi feito

Eu desenhei a ferramenta e defini as regras dela. O código foi escrito com agentes de IA, principalmente o Claude Code, e eu revisei cada mudança.

## Licença

MIT © 2026 [Gustavo Abreu Dias](https://github.com/gustavodias-hash). O pacote para Windows também inclui Python, Qt e PySide6 (LGPLv3) e as bibliotecas do [requirements.txt](requirements.txt), cada um com a própria licença.
