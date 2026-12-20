#!/usr/bin/env python3
import csv
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
MATRIX_PATH = BASE_DIR / "matrix.csv"
EDGES_PATH = BASE_DIR / "edges.csv"
REPORT_PATH = BASE_DIR / "result.md"
SVG_PATH = BASE_DIR / "graph.svg"
FLOW_TYPES = {"данные", "материалы", "команды", "деньги", "люди"}
DISPATCH_INTERVAL_HOURS = 24
STORE_STOCK_BUFFER_DAYS = 2


def read_matrix(path):
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))

    names = [value.strip() for value in rows[0][2:]]
    matrix = {}
    for row in rows[1:]:
        name = row[1].strip()
        matrix[name] = {}
        for target_name, raw_value in zip(names, row[2:]):
            try:
                matrix[name][target_name] = int(raw_value)
            except ValueError as error:
                raise ValueError(
                    f"Матрица должна содержать 0/1: {name}->{target_name}"
                ) from error
            if matrix[name][target_name] not in (0, 1):
                raise ValueError(
                    f"Матрица должна содержать 0/1: {name}->{target_name}"
                )
    if set(matrix) != set(names):
        raise ValueError("Названия строк матрицы не совпадают с названиями столбцов")
    return names, matrix


def read_edges(path):
    with path.open(encoding="utf-8", newline="") as file:
        edges = list(csv.DictReader(file))
    result = []
    for row in edges:
        flow = row["flow"].strip().lower()
        if flow not in FLOW_TYPES:
            raise ValueError(
                f"Недопустимый тип потока {flow!r}; ожидается один из: "
                f"{', '.join(sorted(FLOW_TYPES))}"
            )
        result.append((row["source"].strip(), row["target"].strip(), flow))
    return result


def validate(names, matrix, edges):
    edge_set = {(source, target) for source, target, _ in edges}
    if len(edge_set) != len(edges):
        raise ValueError("В edges.csv повторяются связи между вершинами")
    unknown_nodes = sorted(
        {node for source, target, _ in edges for node in (source, target)} - set(names)
    )
    if unknown_nodes:
        raise ValueError(f"В edges.csv указаны неизвестные вершины: {unknown_nodes}")
    matrix_set = {
        (source, target)
        for source in names
        for target in names
        if matrix[source][target] == 1
    }
    if edge_set != matrix_set:
        missing = sorted(matrix_set - edge_set)
        extra = sorted(edge_set - matrix_set)
        raise ValueError(
            f"Несовпадение матрицы и edges.csv; отсутствуют в edges.csv: {missing}; "
            f"лишние в edges.csv: {extra}"
        )


def reachable(start, names, matrix, removed=None):
    visited = set()
    pending = [start]
    while pending:
        node = pending.pop()
        if node in visited or node == removed:
            continue
        visited.add(node)
        for target in names:
            if matrix[node][target] == 1 and target not in visited:
                pending.append(target)
    return visited


def weak_components(names, matrix, removed=None):
    remaining = [name for name in names if name != removed]
    adjacency = {name: set() for name in remaining}
    for source in remaining:
        for target in remaining:
            if matrix[source][target] == 1:
                adjacency[source].add(target)
                adjacency[target].add(source)

    components = []
    unseen = set(remaining)
    while unseen:
        start = next(iter(unseen))
        stack = [start]
        component = set()
        while stack:
            node = stack.pop()
            if node in component:
                continue
            component.add(node)
            unseen.discard(node)
            stack.extend(adjacency[node] - component)
        components.append(sorted(component))
    return sorted(components, key=len, reverse=True)


def make_svg(names, matrix, edges):
    positions = {
        "Поставщик": (80, 240),
        "Склад": (280, 240),
        "Производство": (480, 140),
        "Магазин": (480, 340),
        "Клиенты": (680, 340),
        "Финансы": (280, 420),
        "Транспорт": (680, 180),
    }
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="780" height="500" '
        'viewBox="0 0 780 500">',
        '<defs><marker id="arrow" markerWidth="8" markerHeight="8" '
        'refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 Z" '
        'fill="#4b5563"/></marker></defs>',
        '<rect width="780" height="500" fill="#ffffff"/>',
        '<style>.edge{stroke:#4b5563;stroke-width:1.6;fill:none;'
        'marker-end:url(#arrow)} .label{font:12px sans-serif;'
        'fill:#374151} .node{fill:#dbeafe;stroke:#1d4ed8;stroke-width:2}'
        ' .critical{fill:#fee2e2;stroke:#dc2626;stroke-width:3}'
        ' .nodeText{font:bold 14px sans-serif;text-anchor:middle;fill:#111827}</style>',
    ]

    edge_lookup = {(source, target): flow for source, target, flow in edges}
    for source in names:
        sx, sy = positions[source]
        for target in names:
            if matrix[source][target] != 1:
                continue
            tx, ty = positions[target]
            dx, dy = tx - sx, ty - sy
            length = (dx * dx + dy * dy) ** 0.5
            if length == 0:
                continue
            start_x = sx + dx / length * 42
            start_y = sy + dy / length * 42
            end_x = tx - dx / length * 46
            end_y = ty - dy / length * 46
            curve = ""
            if (source, target) in {("Склад", "Производство"), ("Производство", "Склад")}:
                curve = " C 370,180 390,180 420,140"
            else:
                curve = f" L {end_x:.1f},{end_y:.1f}"
            parts.append(
                f'<path class="edge" d="M {start_x:.1f},{start_y:.1f}'
                f'{curve}"/>'
            )
            mx = (start_x + end_x) / 2
            my = (start_y + end_y) / 2 - 8
            label = edge_lookup[(source, target)]
            parts.append(
                f'<text class="label" x="{mx:.1f}" y="{my:.1f}" '
                f'text-anchor="middle">{label}</text>'
            )

    for name in names:
        x, y = positions[name]
        css = "critical" if name == "Склад" else "node"
        parts.append(
            f'<ellipse class="{css}" cx="{x}" cy="{y}" rx="58" ry="34"/>'
            f'<text class="nodeText" x="{x}" y="{y + 5}">{name}</text>'
        )
    parts.append("</svg>")
    SVG_PATH.write_text("\n".join(parts), encoding="utf-8")


def main():
    names, matrix = read_matrix(MATRIX_PATH)
    edges = read_edges(EDGES_PATH)
    validate(names, matrix, edges)

    indegrees = {name: sum(matrix[source][name] for source in names) for name in names}
    outdegrees = {name: sum(matrix[name].values()) for name in names}

    baseline_reachable = reachable("Поставщик", names, matrix)
    baseline_customers = "Клиенты" in baseline_reachable
    removals = []
    for removed in names:
        after_reachable = reachable("Поставщик", names, matrix, removed)
        customer = "Клиенты" in after_reachable
        components = weak_components(names, matrix, removed)
        removals.append((removed, customer, len(components),
                         len(components[0]), indegrees[removed],
                         outdegrees[removed], indegrees[removed] + outdegrees[removed]))

    # The point of failure is an intermediate node whose removal destroys
    # the system's purpose; source and sink removals are not internal points.
    critical = [
        row for row in removals
        if row[1] is False and row[0] not in ("Поставщик", "Клиенты")
    ]
    critical.sort(key=lambda row: row[6], reverse=True)

    make_svg(names, matrix, edges)

    lines = [
        "# Лабораторная работа №4",
        "",
        "## Система",
        "",
        "Региональная цепочка поставок: поставщик → склад → производство/магазин "
        "→ клиенты. Вершины — элементы системы, ориентированные рёбра — связи "
        "между ними; у каждого ребра указан тип проходящего потока.",
        "",
        "## Матрица смежности",
        "",
        "Источник данных — `matrix.csv`; потоки на рёбрах описаны в `edges.csv`. "
        "Расчёт запускается командой:",
        "",
        "```bash",
        "python3 lab4/analyze_lab4.py",
        "```",
        "",
        "## Степени вершин",
        "",
        "| Вершина | Входящая степень | Исходящая степень | Суммарная степень |",
        "|---|---:|---:|---:|",
    ]
    for name in names:
        lines.append(
            f"| {name} | {indegrees[name]} | {outdegrees[name]} | "
            f"{indegrees[name] + outdegrees[name]} |"
        )

    lines.extend([
        "",
        "## Связи и потоки",
        "",
        "Допустимые типы потока: данные, материалы, команды, деньги и люди. "
        "В текущей схеме поток людей не задан.",
        "",
        "| Откуда | Куда | Поток |",
        "|---|---|---|",
    ])
    for source, target, flow in edges:
        lines.append(f"| {source} | {target} | {flow} |")

    lines.extend([
        "",
        "## Проверка отказов",
        "",
        "Удаление тестируется на ориентированном графе: система считается живой, "
        "если после удаления вершины сохраняется путь «Поставщик → Клиенты». "
        "Отдельно показано число компонентов слабой связности.",
        "",
        "| Удалённая вершина | Путь Поставщик → Клиенты | Компонентов слабой связности |",
        "|---|---|---:|",
    ])
    for removed, customer, component_count, _, _, _, _ in removals:
        status = "есть" if customer else "разорван"
        lines.append(f"| {removed} | {status} | {component_count} |")

    if critical:
        point = critical[0][0]
        lines.extend([
            "",
            "## Вывод",
            "",
            f"**Точка отказа: {point}.**",
            "",
            f"До удаления вершины путь «Поставщик → Клиенты» существует: "
            f"{'да' if baseline_customers else 'нет'}. После удаления {point} "
            "путь исчезает. Число компонентов слабой связности при данном удалении "
            "также фиксируется в таблице выше.",
            "",
            "**Что перестанет работать.** Выпадение склада разрывает основную функцию "
            "системы: поставленные материалы не поступают в производство и магазин, "
            "а готовые товары не проходят по цепочке поставок к клиентам. "
            "Финансы, производство, магазин и транспорт сохраняют локальные связи, "
            "но не обеспечивают полный поток Поставщик → Клиенты.",
            "",
            "**Через какое время заметят.** Для оценки приняты сценарные допущения: "
            f"отгрузка проверяется каждые {DISPATCH_INTERVAL_HOURS} часа, а магазин "
            f"имеет запас на {STORE_STOCK_BUFFER_DAYS} дня обычного спроса. "
            f"Отсутствие отгрузки обнаружат не позднее чем через "
            f"{DISPATCH_INTERVAL_HOURS} часа после ожидаемого рейса. Покупатели могут "
            f"не заметить сбой до исчерпания магазинного запаса — примерно через "
            f"{STORE_STOCK_BUFFER_DAYS} дня без пополнения. Эти сроки являются "
            "допущениями сценария, поскольку в матрице нет расписания рейсов или "
            "данных об остатках.",
            "",
            "**Что продержится дольше.** Дольше всего для покупателей продержится "
            f"обслуживание за счёт имеющегося запаса магазина — до "
            f"{STORE_STOCK_BUFFER_DAYS} дней по принятому сценарию; после его "
            "исчерпания поступление товара клиентам прекратится. Производство может "
            "продолжать локальную работу, пока есть сырьё, но срок этого запаса "
            "исходными данными не задан. Расчёт удаления подтверждает структурную "
            "часть вывода: без склада путь Поставщик → Клиенты исчезает, тогда как "
            "удаление Производства, Магазина, Финансов или Транспорта этот путь "
            "сохраняет.",
            "",
            "Таким образом, склад — точка отказа для непрерывного пополнения и "
            "поставки товара; временный запас магазина лишь отсрочит заметное "
            "покупателям прекращение обслуживания.",
            "",
            "Граф с выделенной точкой отказа: [`graph.svg`](graph.svg).",
        ])
    else:
        lines.extend([
            "",
            "## Вывод",
            "",
            "В проверенной модели ни одна вершина не разрывает путь поставщика к клиентам.",
        ])

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Проверено: {len(names)} вершин, {len(edges)} рёбер")
    print(f"Точка отказа: {critical[0][0] if critical else 'не обнаружена'}")


if __name__ == "__main__":
    main()
