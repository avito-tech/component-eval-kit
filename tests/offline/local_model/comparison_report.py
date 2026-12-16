from tests.offline.shared.comparison_report import box_bottom, box_line, box_top, verdict_icon


def print_comparison_report(n_cases, results_old, results_new, binary_ci):
    mean, low, high = binary_ci
    old_passed = sum(result.passed for result in results_old)
    new_passed = sum(result.passed for result in results_new)
    print(box_top())
    print(box_line(f'LocalModel · {n_cases} cases'))
    print(box_line(f'OLD {old_passed}/{n_cases}     NEW {new_passed}/{n_cases}'))
    print(box_line(f'{verdict_icon(low, high)} {mean:+.0%}, 95% CI [{low:+.0%}, {high:+.0%}]'))
    print(box_bottom())
