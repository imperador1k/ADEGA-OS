"""Physical neighbours in a shelf. The bottom utility remembers its origin."""
def neighbour(index, direction, count, columns):
    if direction == 'up':
        return 'tabs' if index < columns else index - columns
    if direction == 'down':
        if (index // columns + 1) * columns >= count:
            return 'utility'
        return min(index + columns, count - 1)
    target = index + (-1 if direction == 'left' else 1)
    if 0 <= target < count and index // columns == target // columns:
        return target
    return index
