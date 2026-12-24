# 전원 모드 원클릭 바로가기

Windows 전원 구성표(고성능 / 균형 / 절전)를 한 번의 클릭으로 바꾸는 바로가기를 바탕 화면과 시작 메뉴에 만드는 PowerShell 스크립트입니다.

## 사용법

```powershell
.\Install-PowerPlanShortcuts.ps1          # 바로가기 만들기
.\Install-PowerPlanShortcuts.ps1 -Verify  # 변조 여부 점검
.\Install-PowerPlanShortcuts.ps1 -Remove  # 바로가기 지우기
```

만들어지는 바로가기는 `전원-고성능`, `전원-균형`, `전원-절전` 세 개이고, 각각 `powercfg.exe /setactive <GUID>`를 최소화 상태로 실행합니다.

## 설계에서 정한 것

| 결정 | 이유 |
|---|---|
| 자체 실행 파일 없이 `System32\powercfg.exe`만 대상으로 함 | 바로가기가 가리키는 것이 Windows 서명 바이너리 하나뿐이어야 믿고 쓸 수 있음 |
| 관리자 권한, 네트워크, 레지스트리를 쓰지 않음 | 전원 구성표 전환에는 필요 없음 |
| `-Verify`로 점검 | `powercfg.exe`의 서명 상태를 출력하고, 각 바로가기의 대상과 인자가 처음 만든 값과 같은지 비교해 다르면 "변조 의심"으로 표시 |
| `-Remove`로 원상 복구 | 만든 것만 정확히 지움 |

## 겪은 문제

`WScript.Shell` COM 객체는 한글이 든 경로를 ANSI로 처리해 바로가기 저장에 실패합니다. 그래서 ASCII로 된 임시 이름으로 먼저 저장한 뒤 한글 이름으로 바꿉니다. 점검할 때는 한글 경로를 제대로 다루는 `Shell.Application`으로 바로가기를 읽습니다.

## 참고

GUID 세 개는 Windows 표준 전원 구성표의 고정값입니다. 제조사 도구가 구성표를 지웠거나 바꾼 PC에서는 해당 구성표가 없을 수 있습니다.
