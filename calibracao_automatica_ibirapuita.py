#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
==========================================================================
  CALIBRAÇÃO AUTOMÁTICA DO HYDROBID
  Bacia do Rio Ibirapuita - Estação Alegrete (COMID 315873500)
  
  Estratégia:
    Fase 1 - Otimização stepwise (CN -> Rcoeff -> Seepage -> AWC)
    Fase 2 - Refinamento local (grid fino CN × Rcoeff)
    Fase 3 - Simulação final com melhores parâmetros
==========================================================================
"""

import subprocess
import os
import re
import math
import time
import csv
import shutil
from datetime import datetime

# ============================================================
# CONFIGURAÇÃO
# ============================================================

WORK_DIR = r"c:\Users\Eliana\OneDrive\Desktop\acer_2026\IBIRAPUITA_20anos"
SETTINGS_FILE = os.path.join(WORK_DIR, "settings.txt")
SETTINGS_BACKUP = os.path.join(WORK_DIR, "settings_backup.txt")
DAILY_OUTPUT = os.path.join(WORK_DIR, "Out", "Ibirapuita", "Alegrete-Daily.csv")
LOG_FILE = os.path.join(WORK_DIR, "calibracao_automatica_resultados.csv")

# Período de avaliação (excluindo warm-up de 2001)
EVAL_START = "2002-01-01"
EVAL_END = "2010-12-31"

# ============================================================
# FAIXAS DE BUSCA DOS PARÂMETROS
# ============================================================

# Fase 1: Busca ampla (stepwise)
CN_VALUES = [0.88, 0.90, 0.93, 0.96, 0.98]
RCOEFF_VALUES = [0.005, 0.015, 0.025]
SEEPAGE_VALUES = [0.001, 0.003, 0.006]
AWC_VALUES = [1.5, 2.5, 3.5]

# Ponto de partida
DEFAULT_CN = 0.93
DEFAULT_RCOEFF = 0.015
DEFAULT_SEEPAGE = 0.003
DEFAULT_AWC = 2.5


# ============================================================
# FUNÇÕES DE MÉTRICAS HIDROLÓGICAS
# ============================================================

def nash_sutcliffe(obs, sim):
    """Coeficiente de Nash-Sutcliffe (NSE). Ideal: 1.0"""
    mean_obs = sum(obs) / len(obs)
    num = sum((o - s) ** 2 for o, s in zip(obs, sim))
    den = sum((o - mean_obs) ** 2 for o in obs)
    if den == 0:
        return float('-inf')
    return 1.0 - num / den


def pbias_calc(obs, sim):
    """Percent Bias (PBIAS). Ideal: 0%. Positivo = superestima"""
    sum_obs = sum(obs)
    if sum_obs == 0:
        return float('inf')
    return 100.0 * sum(s - o for o, s in zip(obs, sim)) / sum_obs


def pearson_corr(obs, sim):
    """Coeficiente de Correlação de Pearson. Ideal: 1.0"""
    n = len(obs)
    if n == 0:
        return 0.0
    mean_o = sum(obs) / n
    mean_s = sum(sim) / n
    cov = sum((o - mean_o) * (s - mean_s) for o, s in zip(obs, sim))
    std_o = math.sqrt(sum((o - mean_o) ** 2 for o in obs))
    std_s = math.sqrt(sum((s - mean_s) ** 2 for s in sim))
    if std_o == 0 or std_s == 0:
        return 0.0
    return cov / (std_o * std_s)


def kge_calc(obs, sim):
    """Kling-Gupta Efficiency (KGE). Ideal: 1.0"""
    r = pearson_corr(obs, sim)
    n = len(obs)
    mean_o = sum(obs) / n
    mean_s = sum(sim) / n
    std_o = math.sqrt(sum((o - mean_o) ** 2 for o in obs) / n)
    std_s = math.sqrt(sum((s - mean_s) ** 2 for s in sim) / n)

    alpha = std_s / std_o if std_o != 0 else 0
    beta = mean_s / mean_o if mean_o != 0 else 0

    return 1.0 - math.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2)


# ============================================================
# MANIPULAÇÃO DO SETTINGS.TXT
# ============================================================

def read_settings():
    """Lê o conteúdo do settings.txt"""
    with open(SETTINGS_FILE, 'r', encoding='utf-8', errors='replace') as f:
        return f.readlines()


def write_settings(lines):
    """Escreve o settings.txt"""
    with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
        f.writelines(lines)


def format_comma(value, decimals=2):
    """Formata número com vírgula como separador decimal (padrão BR)"""
    fmt = f"{value:.{decimals}f}"
    # Remove zeros à direita mantendo mínimo de 'decimals-1' casas
    while fmt.endswith('0') and len(fmt.split('.')[1]) > max(1, decimals - 1):
        fmt = fmt[:-1]
    return fmt.replace('.', ',')


def update_settings(cn, awc, rcoeff, seepage):
    """Atualiza os 4 parâmetros no settings.txt"""
    lines = read_settings()
    new_lines = []

    cn_str = format_comma(cn, 3)
    awc_str = format_comma(awc, 1)

    for line in lines:
        stripped = line.strip()

        # curveNumber = 0,93
        if re.match(r'^curveNumber\s*=', stripped):
            line = f"curveNumber = {cn_str}\r\n"

        # awc = 2,5  (não confundir com awc_table, awc_radio, etc.)
        elif re.match(r'^awc\s*=\s*[\d,]+', stripped):
            line = f"awc = {awc_str}\r\n"

        # rcoefficient =0.015 (não confundir com rcoefficientsinglevalue_radio)
        elif re.match(r'^rcoefficient\s*=\s*[\d.]+', stripped):
            line = f"rcoefficient ={rcoeff}\r\n"

        # seepage =0.003 (não confundir com seepagesinglevalue_radio)
        elif re.match(r'^seepage\s*=\s*[\d.]+', stripped):
            line = f"seepage ={seepage}\r\n"

        new_lines.append(line)

    write_settings(new_lines)


# ============================================================
# EXECUÇÃO DO HYDROBID
# ============================================================

def run_hydrobid():
    """Executa o HydroBID e retorna True se sucesso"""
    try:
        result = subprocess.run(
            ['java', '-jar', 'HydroBID-2.3.jar', '-b', '-f', 'settings.txt'],
            cwd=WORK_DIR,
            capture_output=True,
            text=True,
            timeout=600,
            encoding='latin-1',
            errors='replace'
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        print(" [TIMEOUT]", end="")
        return False
    except Exception as e:
        print(f" [ERRO: {e}]", end="")
        return False


def read_daily_output():
    """Lê o output diário e retorna (obs, sim) para o período de calibração"""
    obs = []
    sim = []

    eval_start = datetime.strptime(EVAL_START, "%Y-%m-%d")
    eval_end = datetime.strptime(EVAL_END, "%Y-%m-%d")

    try:
        with open(DAILY_OUTPUT, 'r', encoding='latin-1', errors='replace') as f:
            reader = csv.reader(f)
            header = next(reader)
            for row in reader:
                if len(row) < 4:
                    continue
                date_str = row[1].strip()
                try:
                    date = datetime.strptime(date_str, "%Y-%m-%d")
                except ValueError:
                    continue

                if eval_start <= date <= eval_end:
                    try:
                        sim_val = float(row[2].strip())
                        obs_val = float(row[3].strip())
                        sim.append(sim_val)
                        obs.append(obs_val)
                    except ValueError:
                        continue
    except FileNotFoundError:
        print(" [ARQUIVO NÃO ENCONTRADO]", end="")

    return obs, sim


def calc_all_metrics(obs, sim):
    """Calcula todas as métricas"""
    if len(obs) == 0 or len(sim) == 0:
        return None
    return {
        'NSE': nash_sutcliffe(obs, sim),
        'PBIAS': pbias_calc(obs, sim),
        'R2': pearson_corr(obs, sim) ** 2,
        'Corr': pearson_corr(obs, sim),
        'KGE': kge_calc(obs, sim),
    }


# ============================================================
# MOTOR DE CALIBRAÇÃO
# ============================================================

def evaluate(cn, awc, rcoeff, seepage):
    """Avalia um conjunto de parâmetros: atualiza, roda e calcula métricas"""
    update_settings(cn, awc, rcoeff, seepage)

    if not run_hydrobid():
        return None

    obs, sim = read_daily_output()
    return calc_all_metrics(obs, sim)


def print_metrics(metrics):
    """Imprime métricas formatadas"""
    if metrics is None:
        print("-> FALHA")
        return
    print(f"-> NSE={metrics['NSE']:.3f} | PBIAS={metrics['PBIAS']:+.1f}% "
          f"| R2={metrics['R2']:.3f} | KGE={metrics['KGE']:.3f}")


def init_log():
    """Inicializa o CSV de resultados"""
    with open(LOG_FILE, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow([
            'Teste', 'Fase', 'CN', 'AWC', 'Rcoeff', 'Seepage',
            'NSE', 'PBIAS(%)', 'R2', 'Correlacao', 'KGE'
        ])


def log_result(test_num, fase, cn, awc, rcoeff, seepage, metrics):
    """Registra resultado no CSV"""
    if metrics is None:
        return
    with open(LOG_FILE, 'a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow([
            test_num, fase,
            f"{cn:.3f}", f"{awc:.1f}", f"{rcoeff:.4f}", f"{seepage:.4f}",
            f"{metrics['NSE']:.4f}", f"{metrics['PBIAS']:.2f}",
            f"{metrics['R2']:.4f}", f"{metrics['Corr']:.4f}", f"{metrics['KGE']:.4f}"
        ])


# ============================================================
# MAIN
# ============================================================

def main():
    start_time = time.time()

    print("=" * 72)
    print("  CALIBRAÇÃO AUTOMÁTICA - HydroBID 2.3")
    print("  Bacia do Rio Ibirapuita - Estação Alegrete (315873500)")
    print(f"  Período de avaliação: {EVAL_START} a {EVAL_END}")
    print(f"  Warm-up: 2001")
    print("=" * 72)

    # Backup do settings original
    shutil.copy2(SETTINGS_FILE, SETTINGS_BACKUP)
    print(f"\n  Backup salvo em: {SETTINGS_BACKUP}")

    init_log()

    best_cn = DEFAULT_CN
    best_rcoeff = DEFAULT_RCOEFF
    best_seepage = DEFAULT_SEEPAGE
    best_awc = DEFAULT_AWC
    best_nse = -999.0
    test_num = 0

    # ================================================================
    # FASE 1: Otimização de CN (parâmetro mais sensível)
    # ================================================================
    print(f"\n{'-' * 72}")
    print(f"  FASE 1: Otimizando Curve Number ({len(CN_VALUES)} testes)")
    print(f"{'-' * 72}")

    for cn in CN_VALUES:
        test_num += 1
        print(f"  [{test_num:3d}] CN={cn:.2f} AWC={best_awc:.1f} "
              f"Rc={best_rcoeff:.4f} Sp={best_seepage:.4f} ", end="")

        metrics = evaluate(cn, best_awc, best_rcoeff, best_seepage)
        print_metrics(metrics)
        log_result(test_num, 'F1-CN', cn, best_awc, best_rcoeff, best_seepage, metrics)

        if metrics and metrics['NSE'] > best_nse:
            best_nse = metrics['NSE']
            best_cn = cn

    print(f"\n  * Melhor CN: {best_cn:.2f} (NSE={best_nse:.4f})")

    # ================================================================
    # FASE 2: Otimização de Rcoefficient
    # ================================================================
    print(f"\n{'-' * 72}")
    print(f"  FASE 2: Otimizando Rcoefficient ({len(RCOEFF_VALUES)} testes)")
    print(f"{'-' * 72}")

    for rc in RCOEFF_VALUES:
        test_num += 1
        print(f"  [{test_num:3d}] CN={best_cn:.2f} AWC={best_awc:.1f} "
              f"Rc={rc:.4f} Sp={best_seepage:.4f} ", end="")

        metrics = evaluate(best_cn, best_awc, rc, best_seepage)
        print_metrics(metrics)
        log_result(test_num, 'F2-Rc', best_cn, best_awc, rc, best_seepage, metrics)

        if metrics and metrics['NSE'] > best_nse:
            best_nse = metrics['NSE']
            best_rcoeff = rc

    print(f"\n  * Melhor Rcoeff: {best_rcoeff:.4f} (NSE={best_nse:.4f})")

    # ================================================================
    # FASE 3: Otimização de Seepage
    # ================================================================
    print(f"\n{'-' * 72}")
    print(f"  FASE 3: Otimizando Seepage ({len(SEEPAGE_VALUES)} testes)")
    print(f"{'-' * 72}")

    for sp in SEEPAGE_VALUES:
        test_num += 1
        print(f"  [{test_num:3d}] CN={best_cn:.2f} AWC={best_awc:.1f} "
              f"Rc={best_rcoeff:.4f} Sp={sp:.4f} ", end="")

        metrics = evaluate(best_cn, best_awc, best_rcoeff, sp)
        print_metrics(metrics)
        log_result(test_num, 'F3-Sp', best_cn, best_awc, best_rcoeff, sp, metrics)

        if metrics and metrics['NSE'] > best_nse:
            best_nse = metrics['NSE']
            best_seepage = sp

    print(f"\n  * Melhor Seepage: {best_seepage:.4f} (NSE={best_nse:.4f})")

    # ================================================================
    # FASE 4: Otimização de AWC
    # ================================================================
    print(f"\n{'-' * 72}")
    print(f"  FASE 4: Otimizando AWC ({len(AWC_VALUES)} testes)")
    print(f"{'-' * 72}")

    for awc in AWC_VALUES:
        test_num += 1
        print(f"  [{test_num:3d}] CN={best_cn:.2f} AWC={awc:.1f} "
              f"Rc={best_rcoeff:.4f} Sp={best_seepage:.4f} ", end="")

        metrics = evaluate(best_cn, awc, best_rcoeff, best_seepage)
        print_metrics(metrics)
        log_result(test_num, 'F4-AWC', best_cn, awc, best_rcoeff, best_seepage, metrics)

        if metrics and metrics['NSE'] > best_nse:
            best_nse = metrics['NSE']
            best_awc = awc

    print(f"\n  * Melhor AWC: {best_awc:.1f} (NSE={best_nse:.4f})")

    # ================================================================
    # FASE 5: Refinamento local (grid fino CN × Rcoeff)
    # ================================================================
    print(f"\n{'-' * 72}")
    print(f"  FASE 5: Refinamento Local (CN × Rcoeff)")
    print(f"{'-' * 72}")

    # Grid fino ao redor dos melhores valores
    cn_fine = [best_cn + i * 0.005 for i in range(-4, 5)]
    cn_fine = [c for c in cn_fine if 0.85 <= c <= 1.0]

    rc_fine = [best_rcoeff + i * 0.002 for i in range(-4, 5)]
    rc_fine = [r for r in rc_fine if 0.002 <= r <= 0.05]

    total_fine = len(cn_fine) * len(rc_fine)
    print(f"  Grid: {len(cn_fine)} CN × {len(rc_fine)} Rcoeff = {total_fine} testes")

    for cn in cn_fine:
        for rc in rc_fine:
            test_num += 1
            print(f"  [{test_num:3d}] CN={cn:.3f} AWC={best_awc:.1f} "
                  f"Rc={rc:.4f} Sp={best_seepage:.4f} ", end="")

            metrics = evaluate(cn, best_awc, rc, best_seepage)
            print_metrics(metrics)
            log_result(test_num, 'F5-Ref', cn, best_awc, rc, best_seepage, metrics)

            if metrics and metrics['NSE'] > best_nse:
                best_nse = metrics['NSE']
                best_cn = cn
                best_rcoeff = rc

    print(f"\n  * Melhor CN: {best_cn:.3f}, Rcoeff: {best_rcoeff:.4f} (NSE={best_nse:.4f})")

    # ================================================================
    # FASE 6: Refinamento de Seepage e AWC com melhores CN/Rcoeff
    # ================================================================
    print(f"\n{'-' * 72}")
    print(f"  FASE 6: Refinamento Seepage × AWC")
    print(f"{'-' * 72}")

    sp_fine = [best_seepage + i * 0.001 for i in range(-3, 4)]
    sp_fine = [s for s in sp_fine if 0.0005 <= s <= 0.01]

    awc_fine = [best_awc + i * 0.25 for i in range(-3, 4)]
    awc_fine = [a for a in awc_fine if 1.0 <= a <= 5.0]

    for sp in sp_fine:
        for awc in awc_fine:
            test_num += 1
            print(f"  [{test_num:3d}] CN={best_cn:.3f} AWC={awc:.2f} "
                  f"Rc={best_rcoeff:.4f} Sp={sp:.4f} ", end="")

            metrics = evaluate(best_cn, awc, best_rcoeff, sp)
            print_metrics(metrics)
            log_result(test_num, 'F6-Ref', best_cn, awc, best_rcoeff, sp, metrics)

            if metrics and metrics['NSE'] > best_nse:
                best_nse = metrics['NSE']
                best_seepage = sp
                best_awc = awc

    # ================================================================
    # RESULTADO FINAL
    # ================================================================
    print(f"\n{'=' * 72}")
    print(f"  SIMULAÇÃO FINAL COM MELHORES PARÂMETROS")
    print(f"{'=' * 72}")

    metrics = evaluate(best_cn, best_awc, best_rcoeff, best_seepage)
    log_result(test_num + 1, 'FINAL', best_cn, best_awc, best_rcoeff, best_seepage, metrics)

    print(f"\n  +-----------------------------------------+")
    print(f"  |  PARÂMETROS CALIBRADOS                   |")
    print(f"  +-----------------------------------------+")
    print(f"  |  Curve Number (CN):   {best_cn:<18.3f} |")
    print(f"  |  AWC (multiplicador): {best_awc:<18.1f} |")
    print(f"  |  Rcoefficient:        {best_rcoeff:<18.4f} |")
    print(f"  |  Seepage:             {best_seepage:<18.4f} |")
    print(f"  +-----------------------------------------+")
    if metrics:
        print(f"  |  NSE:    {metrics['NSE']:<30.4f} |")
        print(f"  |  PBIAS:  {metrics['PBIAS']:<+29.2f}% |")
        print(f"  |  R2:     {metrics['R2']:<30.4f} |")
        print(f"  |  Corr:   {metrics['Corr']:<30.4f} |")
        print(f"  |  KGE:    {metrics['KGE']:<30.4f} |")
    print(f"  +-----------------------------------------+")

    elapsed = time.time() - start_time
    print(f"\n  Total de testes: {test_num}")
    print(f"  Tempo total: {elapsed / 60:.1f} minutos")
    print(f"  Resultados: {LOG_FILE}")
    print(f"  Backup settings: {SETTINGS_BACKUP}")
    print(f"\n  O settings.txt já está configurado com os melhores parâmetros.")
    print(f"  Para restaurar o original: copie settings_backup.txt -> settings.txt")


if __name__ == '__main__':
    main()
