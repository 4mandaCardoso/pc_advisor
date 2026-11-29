"""Gera DADOS DE EXEMPLO para você testar o projeto de ponta a ponta.

ATENÇÃO:
  * data/catalog.csv: as especificações são de peças reais, mas os PREÇOS são fictícios
    (price_source = 'exemplo'). Substitua pelos preços reais (API ou CSV manual).
  * data/train/*_train.csv: dados SINTÉTICOS (gerados por uma fórmula + ruído). Servem só
    para testar o pipeline. NUNCA use resultados treinados com eles no relatório.
    Para o trabalho de verdade, use dados reais de benchmark (veja o guia).

Uso: python -m src.make_example_data
"""
import numpy as np
import pandas as pd

import config

COLUMNS = [
    "id", "category", "name", "vendor", "price_brl", "price_source", "price_date",
    "search_query", "must_include", "exclude_regex", "notes",
    "socket", "ram_type", "form_factor", "max_form_factor", "max_gpu_mm",
    "cores", "threads", "base_clock_ghz", "boost_clock_ghz", "l3_mb", "tdp_w",
    "vram_gb", "boost_clock_mhz", "shaders", "bus_bits", "release_year", "length_mm",
    "capacity_gb", "watts", "bench_score",
]


def _row(**kw):
    r = {c: "" for c in COLUMNS}
    r.update(kw)
    r.setdefault("price_source", "exemplo")
    r["price_source"] = r["price_source"] or "exemplo"
    return r


def build_catalog() -> pd.DataFrame:
    rows = []
    # ---------------- CPUs ----------------
    cpus = [
        ("cpu_r5_5500", "AMD Ryzen 5 5500", "amd", "AM4", 6, 12, 3.6, 4.2, 16, 65, 450, "ryzen 5 5500", "ryzen|5500", ""),
        ("cpu_r5_5600", "AMD Ryzen 5 5600", "amd", "AM4", 6, 12, 3.5, 4.4, 32, 65, 600, "ryzen 5 5600", "ryzen|5600", "5600x|5600g|5600gt"),
        ("cpu_r7_5700x", "AMD Ryzen 7 5700X", "amd", "AM4", 8, 16, 3.4, 4.6, 32, 65, 900, "ryzen 7 5700x", "ryzen|5700x", ""),
        ("cpu_r5_7600", "AMD Ryzen 5 7600", "amd", "AM5", 6, 12, 3.8, 5.1, 32, 65, 1100, "ryzen 5 7600", "ryzen|7600", "7600x"),
        ("cpu_r7_7700", "AMD Ryzen 7 7700", "amd", "AM5", 8, 16, 3.8, 5.3, 32, 65, 1500, "ryzen 7 7700", "ryzen|7700", "7700x"),
        ("cpu_r7_7800x3d", "AMD Ryzen 7 7800X3D", "amd", "AM5", 8, 16, 4.2, 5.0, 96, 120, 2300, "ryzen 7 7800x3d", "ryzen|7800x3d", ""),
        ("cpu_r9_7900", "AMD Ryzen 9 7900", "amd", "AM5", 12, 24, 3.7, 5.4, 64, 65, 2200, "ryzen 9 7900", "ryzen|7900", "7900x"),
        ("cpu_i5_12400f", "Intel Core i5-12400F", "intel", "LGA1700", 6, 12, 2.5, 4.4, 18, 65, 650, "i5 12400f", "12400f", ""),
        ("cpu_i5_13400f", "Intel Core i5-13400F", "intel", "LGA1700", 10, 16, 2.5, 4.6, 20, 65, 950, "i5 13400f", "13400f", ""),
        ("cpu_i7_13700k", "Intel Core i7-13700K", "intel", "LGA1700", 16, 24, 3.4, 5.4, 30, 125, 2200, "i7 13700k", "13700k", ""),
    ]
    for (i, n, v, s, c, t, bc, bo, l3, tdp, p, q, m, ex) in cpus:
        rows.append(_row(id=i, category="cpu", name=n, vendor=v, socket=s, cores=c, threads=t,
                         base_clock_ghz=bc, boost_clock_ghz=bo, l3_mb=l3, tdp_w=tdp,
                         price_brl=p, search_query=q, must_include=m, exclude_regex=ex))
    # ---------------- GPUs ----------------
    gpus = [
        ("gpu_rtx3060", "NVIDIA GeForce RTX 3060 12GB", "nvidia", 12, 170, 1777, 3584, 192, 2021, 250, 1700, "rtx 3060 12gb", "3060", r"\bti\b|3060 ti|3060ti"),
        ("gpu_rtx4060", "NVIDIA GeForce RTX 4060 8GB", "nvidia", 8, 115, 2460, 3072, 128, 2023, 240, 1900, "rtx 4060 8gb", "4060", r"\bti\b|4060 ti|4060ti"),
        ("gpu_rtx4060ti", "NVIDIA GeForce RTX 4060 Ti 8GB", "nvidia", 8, 160, 2535, 4352, 128, 2023, 250, 2800, "rtx 4060 ti 8gb", "4060|ti", ""),
        ("gpu_rtx4070s", "NVIDIA GeForce RTX 4070 Super 12GB", "nvidia", 12, 220, 2475, 7168, 192, 2024, 300, 4500, "rtx 4070 super 12gb", "4070|super", r"\bti\b"),
        ("gpu_rtx4070tis", "NVIDIA GeForce RTX 4070 Ti Super 16GB", "nvidia", 16, 285, 2610, 8448, 256, 2024, 320, 6500, "rtx 4070 ti super 16gb", "4070|ti|super", ""),
        ("gpu_rx7600", "AMD Radeon RX 7600 8GB", "amd", 8, 165, 2655, 2048, 128, 2023, 240, 1600, "rx 7600 8gb", "7600", "7600 xt|7600xt"),
        ("gpu_rx7700xt", "AMD Radeon RX 7700 XT 12GB", "amd", 12, 245, 2544, 3456, 192, 2023, 300, 2900, "rx 7700 xt 12gb", "7700", ""),
        ("gpu_rx7800xt", "AMD Radeon RX 7800 XT 16GB", "amd", 16, 263, 2430, 3840, 256, 2023, 320, 3600, "rx 7800 xt 16gb", "7800", ""),
    ]
    for (i, n, v, vr, tdp, clk, sh, bus, yr, ln, p, q, m, ex) in gpus:
        rows.append(_row(id=i, category="gpu", name=n, vendor=v, vram_gb=vr, tdp_w=tdp,
                         boost_clock_mhz=clk, shaders=sh, bus_bits=bus, release_year=yr,
                         length_mm=ln, price_brl=p, search_query=q, must_include=m,
                         exclude_regex=ex,
                         notes="Comprimento da placa é aproximado e varia por fabricante."))
    # ---------------- Placas-mãe ----------------
    bios = "CPUs Intel de 13ª geração podem exigir atualização de BIOS."
    mbs = [
        ("mb_a520m", "Placa-mãe A520M (AM4, DDR4, mATX)", "AM4", "ddr4", "matx", 450, "placa mae a520m am4", ""),
        ("mb_b550m", "Placa-mãe B550M (AM4, DDR4, mATX)", "AM4", "ddr4", "matx", 650, "placa mae b550m am4", ""),
        ("mb_b550_atx", "Placa-mãe B550 (AM4, DDR4, ATX)", "AM4", "ddr4", "atx", 850, "placa mae b550 atx am4", ""),
        ("mb_b650m", "Placa-mãe B650M (AM5, DDR5, mATX)", "AM5", "ddr5", "matx", 900, "placa mae b650m am5", ""),
        ("mb_b650_atx", "Placa-mãe B650 (AM5, DDR5, ATX)", "AM5", "ddr5", "atx", 1200, "placa mae b650 atx am5", ""),
        ("mb_h610m", "Placa-mãe H610M (LGA1700, DDR4, mATX)", "LGA1700", "ddr4", "matx", 500, "placa mae h610m ddr4", bios),
        ("mb_b660m", "Placa-mãe B660M (LGA1700, DDR4, mATX)", "LGA1700", "ddr4", "matx", 750, "placa mae b660m ddr4", bios),
        ("mb_b760m", "Placa-mãe B760M (LGA1700, DDR5, mATX)", "LGA1700", "ddr5", "matx", 900, "placa mae b760m ddr5", ""),
        ("mb_z790_atx", "Placa-mãe Z790 (LGA1700, DDR5, ATX)", "LGA1700", "ddr5", "atx", 1700, "placa mae z790 ddr5", ""),
    ]
    for (i, n, s, rt, ff, p, q, note) in mbs:
        rows.append(_row(id=i, category="motherboard", name=n, vendor="", socket=s, ram_type=rt,
                         form_factor=ff, price_brl=p, search_query=q, notes=note,
                         must_include=q.split()[2] if len(q.split()) > 2 else ""))
    # ---------------- RAM ----------------
    for (i, n, rt, cap, p, q) in [
        ("ram_16_ddr4", "Memória 16GB (2x8) DDR4 3200", "ddr4", 16, 200, "memoria ram 16gb ddr4 3200 2x8"),
        ("ram_32_ddr4", "Memória 32GB (2x16) DDR4 3200", "ddr4", 32, 380, "memoria ram 32gb ddr4 3200 2x16"),
        ("ram_16_ddr5", "Memória 16GB (2x8) DDR5 5600", "ddr5", 16, 330, "memoria ram 16gb ddr5 5600 2x8"),
        ("ram_32_ddr5", "Memória 32GB (2x16) DDR5 5600", "ddr5", 32, 600, "memoria ram 32gb ddr5 5600 2x16"),
    ]:
        rows.append(_row(id=i, category="ram", name=n, ram_type=rt, capacity_gb=cap,
                         price_brl=p, search_query=q))
    # ---------------- SSD ----------------
    for (i, n, cap, p, q) in [
        ("ssd_500", "SSD NVMe 500GB", 500, 220, "ssd nvme m.2 500gb"),
        ("ssd_1tb", "SSD NVMe 1TB", 1000, 380, "ssd nvme m.2 1tb"),
        ("ssd_2tb", "SSD NVMe 2TB", 2000, 700, "ssd nvme m.2 2tb"),
    ]:
        rows.append(_row(id=i, category="ssd", name=n, capacity_gb=cap, price_brl=p, search_query=q))
    # ---------------- Fontes ----------------
    for (i, n, w, p, q) in [
        ("psu_550", "Fonte 550W 80 Plus Bronze", 550, 280, "fonte 550w 80 plus bronze"),
        ("psu_650", "Fonte 650W 80 Plus Bronze", 650, 350, "fonte 650w 80 plus bronze"),
        ("psu_750", "Fonte 750W 80 Plus Gold", 750, 450, "fonte 750w 80 plus gold"),
        ("psu_850", "Fonte 850W 80 Plus Gold", 850, 600, "fonte 850w 80 plus gold"),
    ]:
        rows.append(_row(id=i, category="psu", name=n, watts=w, price_brl=p, search_query=q))
    # ---------------- Gabinetes ----------------
    for (i, n, mg, ff, p, q) in [
        ("case_matx", "Gabinete mATX (placa de vídeo até 300 mm)", 300, "matx", 250, "gabinete gamer matx"),
        ("case_atx_m", "Gabinete ATX médio (placa de vídeo até 340 mm)", 340, "atx", 350, "gabinete gamer atx mid tower"),
        ("case_atx_g", "Gabinete ATX grande (placa de vídeo até 400 mm)", 400, "atx", 600, "gabinete atx full tower"),
    ]:
        rows.append(_row(id=i, category="case", name=n, max_gpu_mm=mg, max_form_factor=ff,
                         price_brl=p, search_query=q))
    return pd.DataFrame(rows, columns=COLUMNS)


def synthetic_gpu_train(n=400, seed=config.SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    vendor = rng.choice(["nvidia", "amd", "intel"], n, p=[0.5, 0.4, 0.1])
    shaders = np.exp(rng.uniform(np.log(768), np.log(16000), n)).round()
    clock = rng.uniform(1300, 2900, n).round()
    vram = rng.choice([4, 6, 8, 10, 12, 16, 24], n)
    bus = rng.choice([64, 96, 128, 192, 256, 320, 384], n)
    year = rng.integers(2017, 2026, n)
    tdp = (shaders / 60 + rng.normal(40, 15, n)).clip(30, 450).round()
    k = np.where(vendor == "nvidia", 1.0, np.where(vendor == "amd", 0.9, 0.7))
    score = k * (shaders * clock / 1e6) ** 0.85 * 900 * (1 + 0.015 * (vram - 8))
    score = score * rng.lognormal(0, 0.08, n)
    return pd.DataFrame({"vendor": vendor, "vram_gb": vram, "tdp_w": tdp, "boost_clock_mhz": clock,
                         "shaders": shaders, "bus_bits": bus, "release_year": year,
                         "bench_score": score.round()})


def synthetic_cpu_train(n=400, seed=config.SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    vendor = rng.choice(["amd", "intel"], n)
    cores = rng.choice([2, 4, 6, 8, 10, 12, 14, 16, 20, 24], n)
    threads = (cores * rng.choice([1, 2], n, p=[0.3, 0.7])).astype(int)
    base = rng.uniform(2.2, 4.5, n).round(1)
    boost = (base + rng.uniform(0.3, 1.6, n)).round(1)
    l3 = (cores * rng.uniform(2, 6, n)).round()
    tdp = (35 + cores * 4 + rng.normal(0, 8, n)).clip(35, 253).round()
    score = (cores ** 0.8) * boost * 1250 * np.where(vendor == "amd", 1.03, 1.0) + l3 * 40
    score = score * rng.lognormal(0, 0.07, n)
    return pd.DataFrame({"vendor": vendor, "cores": cores, "threads": threads,
                         "base_clock_ghz": base, "boost_clock_ghz": boost, "l3_mb": l3,
                         "tdp_w": tdp, "bench_score": score.round()})


def main():
    config.DATA_DIR.mkdir(exist_ok=True)
    config.TRAIN_DIR.mkdir(parents=True, exist_ok=True)
    cat = build_catalog()
    cat.to_csv(config.CATALOG_CSV, index=False)
    synthetic_gpu_train().to_csv(config.TRAIN_DIR / "gpu_train.csv", index=False)
    synthetic_cpu_train().to_csv(config.TRAIN_DIR / "cpu_train.csv", index=False)
    print(f"Catálogo de exemplo: {len(cat)} peças -> {config.CATALOG_CSV}")
    print("Dados de treino SINTÉTICOS (só para testar) em data/train/")


if __name__ == "__main__":
    main()
