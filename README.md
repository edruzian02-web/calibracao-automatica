# Calibração Automática - HydroBID

Este repositório contém um script em Python desenvolvido para automatizar o processo de calibração do modelo **HydroBID 2.3**. 
O código foi configurado para a Bacia do Rio Ibirapuitã - Estação Alegrete (COMID 315873500), mas pode ser adaptado para outras bacias.

## O que o script faz?

O script `calibracao_automatica.py` atua como um motor de busca para encontrar a melhor combinação de parâmetros hidrológicos que maximizem o coeficiente de Nash-Sutcliffe (NSE) e outras métricas de eficiência (PBIAS, R², KGE).

A calibração ocorre em 6 fases de otimização:
1. Otimização de *Curve Number* (CN)
2. Otimização de *Rcoefficient*
3. Otimização de *Seepage*
4. Otimização de *AWC*
5. Refinamento Local (Grid fino entre CN e Rcoeff)
6. Refinamento de Seepage e AWC

O script modifica automaticamente o arquivo `settings.txt`, executa o `HydroBID-2.3.jar` via terminal, lê o arquivo de saída gerado (`Alegrete-Daily.csv`) e calcula as métricas.

## Como usar

1. Coloque o script na mesma pasta do seu arquivo `settings.txt` e do executável `HydroBID-2.3.jar`.
2. Certifique-se de que a estrutura de saída do HydroBID (pasta `Out/Ibirapuita/`) existe.
3. Abra o terminal na pasta e execute:

```bash
python calibracao_automatica.py
```

## Resultados

Ao final da execução:
- Um log detalhado com todos os testes é salvo em `calibracao_automatica_resultados.csv`.
- O arquivo `settings.txt` ficará configurado com os melhores parâmetros encontrados.
- Um backup do seu settings original é salvo automaticamente como `settings_backup.txt`.

## Requisitos

O script utiliza apenas bibliotecas padrão do Python (como `os`, `csv`, `math`, `subprocess`), não sendo necessária a instalação de pacotes externos via `pip`. Basta ter o **Python 3** instalado.
