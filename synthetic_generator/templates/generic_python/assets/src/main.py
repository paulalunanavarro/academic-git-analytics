from .services import calculate_average


def summarize(values):
    return {"count": len(values), "average": calculate_average(values)}


if __name__ == "__main__":
    print(summarize([6, 7, 8]))
