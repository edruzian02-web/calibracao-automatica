# Calibração Automática - HydroBID

Este repositório contém scripts em Python desenvolvidos para automatizar o processo de calibração do modelo **HydroBID 2.3**. 

O repositório disponibiliza as rotinas automatizadas desenvolvidas para duas bacias de estudo:
1. **Bacia do Rio Ibirapuitã - Estação Alegrete** (Artigo 1) -> Arquivo: `calibracao_automatica_ibirapuita.py`
2. **Bacia do Rio Santa Maria** (Artigo 2) -> Arquivo: `calibracao_automatica_santamaria.py`

## O que os scripts fazem?

Os scripts atuam como um motor de busca para encontrar a melhor combinação de parâmetros hidrológicos que maximizem o coeficiente de Nash-Sutcliffe (NSE) e outras métricas de eficiência hidrológica (como PBIAS e KGE).

A calibração ocorre em múltiplas fases de otimização iterativa (stepwise), ajustando parâmetros-chave como *Curve Number* (CN), *Rcoefficient*, *Seepage* e *AWC*, com grids de refinamento local.

O script modifica automaticamente o arquivo de parâmetros (`settings.txt`), invoca a execução do `HydroBID-2.3.jar` em *background*, realiza a leitura dos arquivos de saída gerados (ex: `Alegrete-Daily.csv`) e calcula as métricas de aderência.

## Como usar

1. Faça o download do script desejado e coloque-o no diretório raiz do seu projeto Hydro-BID (na mesma pasta do executável `HydroBID-2.3.jar` e do `settings.txt`).
2. Certifique-se de que a estrutura de pastas de saída do HydroBID (pasta `Out/`) existe e corresponde à configurada no script.
3. Abra o prompt de comando ou terminal no diretório e execute:

```bash
python calibracao_automatica_ibirapuita.py
```
ou
```bash
python calibracao_automatica_santamaria.py
```

## Resultados

Ao final da execução, o script garante que:
- Um log detalhado contendo a evolução de todos os testes seja salvo em formato CSV.
- O arquivo `settings.txt` seja atualizado e configurado com a melhor combinação de parâmetros encontrada para maximizar o Nash-Sutcliffe.
- Um backup de segurança do seu `settings.txt` original seja salvo automaticamente antes do início das iterações.

## Requisitos

Os scripts foram desenvolvidos buscando máxima compatibilidade, utilizando bibliotecas padrão (built-in) do Python (como `os`, `csv`, `math`, `subprocess`), dispensando a instalação de pacotes externos na rotina principal de otimização. Requer apenas ter o **Python 3** instalado no sistema.
