# Ghidra 보조 스크립트

Ghidra를 창 없이(headless) 돌리면서 바이너리를 조사할 때 반복해서 쓴 스크립트입니다. 모두 대상에 묶인 주소나 상수 없이 인자를 받아 동작합니다.

| 스크립트 | 인자 | 하는 일 |
|---|---|---|
| `Callers.java` | 주소 1개 이상 | 각 주소를 참조하는 곳과 그 함수를 한 단계 출력 |
| `DecompileAt.java` | 주소 1개 이상 | 해당 주소가 속한 함수를 디컴파일해 출력 |
| `DecompileAt.py` | 주소 1개 이상 | 위와 같은 일을 하는 파이썬판 (PyGhidra가 있는 환경용) |
| `FindConstPairs.java` | 상수 2개 또는 3개 | 그 상수들을 모두 명령어 피연산자로 쓰는 함수 찾기 |
| `FindFourConsts.java` | 상수 4개 | 위의 4개판 |
| `FindRefs.java` | 키워드 1개 이상 | 메모리에서 ASCII 키워드를 찾고 그것을 참조하는 코드 출력 |
| `FindArchiveUsers.java` | 없음 | "resources"가 든 문자열과 파일 입출력 함수(`CreateFile`, `ReadFile`, `fopen` 등)를 함께 참조하는 함수 찾기 |

## 실행

```
analyzeHeadless <프로젝트 폴더> <프로젝트 이름> -process <프로그램> -noanalysis ^
    -scriptPath <이 폴더> -postScript DecompileAt.java 0x401000
```

## 왜 이런 스크립트인가

알 수 없는 파일 형식을 읽는 코드를 찾을 때는 "이 문자열을 쓰는 함수", "이 상수 조합을 쓰는 함수"로 후보를 좁히고, 후보를 디컴파일해 읽고, 호출자를 따라 올라가는 일을 되풀이합니다. 그 세 가지 동작을 인자만 바꿔 다시 돌릴 수 있게 나눈 것입니다. 알려진 알고리즘은 초기화 상수나 표의 값이 정해져 있어서, 상수 조합 검색으로 구현 위치를 찾을 수 있습니다.

## 저장소에 없는 것

분석 대상 바이너리, Ghidra 프로젝트, 디컴파일 결과 로그는 타사 프로그램에서 나온 것이라 넣지 않았습니다. 스크립트만 있습니다.

`DecompileAt.py`는 PyGhidra가 없는 환경에서는 실행되지 않아, 실제 작업에서는 Java판을 썼습니다.
