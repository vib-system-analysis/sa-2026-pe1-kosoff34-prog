#!/usr/bin/env python3
import csv
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
MATRIX_PATH = BASE_DIR / "matrix.csv"
EDGES_PATH = BASE_DIR / "edges.csv"
REPORT_PATH = BASE_DIR / "result.md"
SVG_PATH = BASE_DIR / "graph.svg"
FLOW_TYPES = {"данные", "материалы", "команды", "деньги", "люди"}
SOURCE_NODE = "Договор"
SINK_NODE = "Заключение"
POINT_OF_FAILURE = "Нейросеть"
MODEL_HEALTH_CHECK_INTERVAL_MINUTES = 5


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
        flow = row["поток"].strip().lower()
        if flow not in FLOW_TYPES:
            raise ValueError(
                f"Недопустимый тип потока {flow!r}; ожидается один из: "
                f"{', '.join(sorted(FLOW_TYPES))}"
            )
        result.append((row["откуда"].strip(), row["куда"].strip(), flow))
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
        "Договор": (95, 140),
        "Владелец": (95, 390),
        "Портал": (285, 265),
        "Распознавание": (465, 140),
        "Нейросеть": (655, 140),
        "База знаний": (465, 390),
        "Юрист": (840, 140),
        "Заключение": (1020, 265),
        "Архив": (840, 430),
    }
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="540" '
        'viewBox="0 0 1160 540">',
        '<defs><marker id="arrow" markerWidth="8" markerHeight="8" '
        'refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 Z" '
        'fill="#4b5563"/></marker></defs>',
        '<rect width="1160" height="540" fill="#ffffff"/>',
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
            parts.append(
                f'<path class="edge" d="M {start_x:.1f},{start_y:.1f}'
                f' L {end_x:.1f},{end_y:.1f}"/>'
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
        css = "critical" if name == POINT_OF_FAILURE else "node"
        parts.append(
            f'<ellipse class="{css}" cx="{x}" cy="{y}" rx="72" ry="38"/>'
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

    baseline_reachable = reachable(SOURCE_NODE, names, matrix)
    baseline_goal_reachable = SINK_NODE in baseline_reachable
    removals = []
    for removed in names:
        after_reachable = reachable(SOURCE_NODE, names, matrix, removed)
        goal_reachable = SINK_NODE in after_reachable
        components = weak_components(names, matrix, removed)
        removals.append((removed, goal_reachable, len(components),
                         len(components[0]), indegrees[removed],
                         outdegrees[removed], indegrees[removed] + outdegrees[removed]))

    # The point of failure is an intermediate node whose removal destroys
    # the system's purpose; source and sink removals are not internal points.
    critical = [
        row for row in removals
        if row[1] is False and row[0] not in (SOURCE_NODE, SINK_NODE)
    ]
    critical.sort(key=lambda row: row[6], reverse=True)
    if POINT_OF_FAILURE not in {row[0] for row in critical}:
        raise ValueError(
            f"Удаление {POINT_OF_FAILURE} не должно разрывать путь "
            f"{SOURCE_NODE} → {SINK_NODE}"
        )
    other_critical = ", ".join(
        row[0] for row in critical if row[0] != POINT_OF_FAILURE
    ) or "нет"

    make_svg(names, matrix, edges)

    lines = [
        "# Лабораторная работа №4",
        "",
        "## Система",
        "",
        "«НейроЮрист» — целевая система первичного разбора договора до подписания. "
        "Владелец загружает договор и задаёт запрос; портал передаёт файл на "
        "оптическое распознавание текста, "
        "нейросеть выделяет условия об оплате, неустойке, ответственности и "
        "уведомлениях, сопоставляет их с базой знаний и предлагает потенциальные "
        "риски. Юрист проверяет черновой анализ, после чего формируется заключение "
        "и протокол разногласий. Решение о подписании остаётся за владельцем.",
        "",
        "Это целевая модель с нейросетью, а не описание фактического процесса: "
        "в лабораторных №1–3 нейросети не использовались, проверка выполнялась вручную.",
        "",
        "Вершины обозначают элементы системы, ориентированные рёбра — связи; "
        "у каждого ребра указан проходящий поток.",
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
        "Входящая степень вершины — это количество ориентированных рёбер, которые "
        "входят в вершину, то есть количество связей вида «другая вершина → данная "
        "вершина». Исходящая степень — количество рёбер, которые выходят из вершины, "
        "то есть количество связей вида «данная вершина → другая вершина». Суммарная "
        "степень равна их сумме.",
        "",
        "Условие расчёта: матрица хранит ориентированный граф, поэтому одно ребро "
        "учитывается только в одном направлении. Для вершины $v$ используются "
        r"формулы $deg^{-}(v) = \sum_u A_{uv}$ и $deg^{+}(v) = \sum_u A_{vu}$; "
        r"сумма равна $deg(v) = deg^{-}(v) + deg^{+}(v)$. В данной матрице петли "
        "отсутствуют.",
        "",
        "Например, для «Нейросети» входящие степени равны 2: она получает данные от "
        "«Распознавания» и «Базы знаний»; исходящих рёбер тоже 2: к «Юристу» и "
        "«Архиву». Поэтому суммарная степень равна $2 + 2 = 4$.",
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
        "В этой модели используются данные, материалы и команды. Платежи и "
        "перемещение людей не моделируются: они не относятся к потоку разбора "
        "документа в заданных границах системы.",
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
        f"если после удаления вершины сохраняется путь «{SOURCE_NODE} → {SINK_NODE}». "
        "Он означает, что исходный договор всё ещё может пройти через систему и "
        "превратиться в заключение. Отдельно показано число компонентов слабой "
        "связности.",
        "",
        f"| Удалённая вершина | Путь {SOURCE_NODE} → {SINK_NODE} | "
        "Компонентов слабой связности |",
        "|---|---|---:|",
    ])
    for removed, goal_reachable, component_count, _, _, _, _ in removals:
        status = "есть" if goal_reachable else "разорван"
        lines.append(f"| {removed} | {status} | {component_count} |")

    if critical:
        point = POINT_OF_FAILURE
        lines.extend([
            "",
            "## Вывод",
            "",
            f"**Точка отказа: {point}.**",
            "",
            f"До удаления вершины путь «{SOURCE_NODE} → {SINK_NODE}» существует: "
            f"{'да' if baseline_goal_reachable else 'нет'}. После удаления {point} "
            "путь исчезает. Число компонентов слабой связности при данном удалении "
            "также фиксируется в таблице выше.",
            "",
            "**Что перестанет работать.** Без нейросетевого анализатора договор "
            "не пройдёт автоматическое извлечение и ранжирование спорных условий; "
            "система не подготовит черновик рисков и заключение для проверки юристом. "
            "Сам файл и уже сохранённые материалы останутся доступны.",
            "",
            "**Через какое время заметят.** Принято сценарное допущение: доступность "
            f"сервиса модели проверяется каждые {MODEL_HEALTH_CHECK_INTERVAL_MINUTES} "
            "минут. При таком расписании техническая команда получит сигнал не "
            "позднее чем через этот интервал; владелец заметит сбой при первой "
            "попытке анализа. Это проектное допущение, а не измеренный показатель.",
            "",
            "**Что продержится дольше.** Архив уже загруженных договоров и "
            "заключений остаётся доступен. Вне этого графа владелец может вернуться "
            "к ручной консультации юриста из лабораторной №3; её длительность и "
            "результат здесь не рассчитываются. Расчёт показывает, что удаление "
            f"{point} разрывает путь «{SOURCE_NODE} → {SINK_NODE}». Другие "
            f"структурно критичные узлы по таблице: {other_critical}.",
            "",
            "Таким образом, нейросеть — точка отказа именно для автоматического "
            "нейросетевого разбора договора. Это не единственная возможная причина остановки: "
            f"удаление узлов {other_critical} также разрывает путь в модели. "
            "Сохранение оригинала и переход к ручной консультации смягчают простой, "
            "но не восстанавливают автоматический путь к заключению.",
            "",
            "Граф с выделенной точкой отказа: [`graph.svg`](graph.svg).",
        ])
    else:
        lines.extend([
            "",
            "## Вывод",
            "",
            f"В проверенной модели ни одна вершина не разрывает путь "
            f"{SOURCE_NODE} → {SINK_NODE}.",
        ])

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Проверено: {len(names)} вершин, {len(edges)} рёбер")
    print(f"Точка отказа: {POINT_OF_FAILURE if critical else 'не обнаружена'}")


if __name__ == "__main__":
    main()
