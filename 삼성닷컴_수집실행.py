# 삼성닷컴_productDB.ipynb 의 코드를 그대로 읽어 실행하는 런처
# (노트북을 수정하면 이 런처도 자동으로 수정된 코드를 실행함)
import json, os, sys, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.join(HERE, "삼성닷컴_productDB.ipynb")
os.chdir(HERE)   # 엑셀 파일이 노트북과 같은 폴더에 저장되도록


def load_code(nb_path):
    with open(nb_path, encoding="utf-8") as f:
        nb = json.load(f)
    blocks = []
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        src = "".join(cell["source"])
        if "widgets.Button" in src:          # 주피터 전용 버튼 셀은 건너뜀
            continue
        lines = [l for l in src.splitlines()
                 if not l.strip().startswith(("import ipywidgets", "from IPython"))]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def main():
    ns = {"__name__": "__nb__", "display": print}
    exec(compile(load_code(NB), NB, "exec"), ns)
    df = ns["run_all"]()
    print()
    print(df.head(20).to_string())


if __name__ == "__main__":
    try:
        main()
        print("\n완료되었습니다.")
    except Exception:
        traceback.print_exc()
        print("\n오류가 발생했습니다.")
    try:
        input("\n엔터를 누르면 창이 닫힙니다...")
    except EOFError:      # 창 없이(백그라운드) 실행된 경우
        pass
