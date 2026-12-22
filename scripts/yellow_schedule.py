if not __package__:
    import _bootstrap

from libs.yellow_schedule import METHODS, solve

if __name__ == "__main__":
    for method in METHODS:
        print(solve(method), flush=True)
