# Build para Windows

## Receita curta

Numa máquina Windows 64 bits com **Python 3.11** no PATH:

```bat
build\build.bat
```

O script cria o `.venv`, instala as dependências, **roda os testes**, roda o
**smoke test** e só então empacota. Se qualquer etapa falhar, o build para.

Resultado: `dist\BodyDash\BodyDash.exe` — pasta autocontida, sem
instalador e sem dependências no sistema (~480 MB, ~180 MB compactada).

## O que o script faz

| Etapa | Comando |
|---|---|
| 1 | verifica o Python |
| 2 | cria/ativa `.venv` |
| 3 | `pip install -r requirements-dev.txt` e `pip install -e .` |
| 4 | `pytest -q` — **build aborta se algum teste falhar** |
| 5 | `python -m bodydash.tools.smoke` |
| 6 | `pyinstaller build\bodydash.spec` |

## Gerar o `.exe` a partir do Linux

O PyInstaller **não faz cross-compile**: ele inspeciona o interpretador em
execução para decidir o que empacotar. Então, em vez de fingir que dá, o
script abaixo monta um ambiente Windows de verdade e roda o PyInstaller
dentro dele:

```bash
sudo apt-get install -y wine64 xvfb
build/build_windows_from_linux.sh
```

O que ele faz:

1. baixa um **CPython 3.11 real de Windows** (python-build-standalone);
2. baixa as wheels `win_amd64` do PyPI (`pip download --platform win_amd64`);
3. instala essas wheels no interpretador Windows, sob **Wine**;
4. roda o PyInstaller normalmente ali dentro;
5. **valida o binário**: executa `BodyDash.exe --selftest` e roda 600
   quadros do jogo com `--fake-pose --headless`.

O resultado é um PE32+ x86-64 idêntico ao que sairia de uma máquina
Windows — foi assim que a build entregue neste repositório foi produzida.

Duas armadilhas que o script já contorna:

- redirecionar a saída do Wine direto para um arquivo faz o CPython morrer
  com `init_sys_streams: can't initialize sys standard streams`; use pipe;
- o Panda3D recusa caminhos do Windows (a barra invertida é escape), o que
  quebra fonte, sons e gráficos no build congelado. Ver
  `src/bodydash/app/panda_paths.py` e o teste que guarda essa regra.

## Build manual

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .
pytest -q
pyinstaller --noconfirm --clean --workpath build\pyinstaller --distpath dist build\bodydash.spec
```

## Sobre o `.spec`

`build/bodydash.spec` resolve três problemas concretos:

- **Ponto de entrada.** PyInstaller executa o script de entrada como
  `__main__`, sem contexto de pacote, então `app/main.py` (que usa imports
  relativos) não pode ser a entrada. `build/launcher.py` faz a ponte.
- **Dados que só existem em tempo de execução.** `collect_all` traz os
  modelos e plugins do Panda3D, os pesos `.tflite` e grafos `.binarypb` do
  MediaPipe, e os dados do OpenCV e do matplotlib. Sem isso o executável
  abre e morre na primeira inferência.
- **Tamanho.** A *wheel* do MediaPipe anuncia extras de *model maker* e
  GenAI que arrastam JAX, SciPy, TensorFlow e `ml_dtypes` — cerca de
  450 MB que a estimativa de pose não usa. O spec exclui esses pacotes,
  levando a build de 920 MB para 480 MB.

## Verificando a build

```bat
dist\BodyDash\BodyDash.exe --diagnose
dist\BodyDash\BodyDash.exe --selftest
dist\BodyDash\BodyDash.exe --list-cameras
dist\BodyDash\BodyDash.exe --headless --no-pose --smoke-frames 300
dist\BodyDash\BodyDash.exe --windowed --debug
```

`--selftest` é o teste que importa: ele cria o backend de pose e roda uma
inferência de verdade. Se ele passa, os pesos do MediaPipe foram
empacotados corretamente.

## Distribuindo

```bat
powershell Compress-Archive -Path dist\BodyDash\* -DestinationPath BodyDash-1.0.0-win64.zip
```

O jogador descompacta e roda o `.exe`. Sem instalador, sem registro, sem
privilégios de administrador. O SmartScreen do Windows vai avisar sobre um
executável não assinado na primeira execução — assinar exige um
certificado de *code signing*, que está fora do escopo do MVP.

## MediaPipe novo (Tasks API)

`requirements.txt` fixa `mediapipe<0.10.30` de propósito: essa linha embute
os pesos de pose na *wheel*, então o jogo roda **sem internet**.

Se você precisar de uma versão mais nova (só tem a Tasks API), baixe o
modelo uma vez antes de empacotar:

```bat
python scripts\fetch_model.py --model full
```

O arquivo vai para `src\bodydash\assets\models\` e o `.spec` o inclui
na build. Depois disso o jogo continua totalmente offline.

## Alternativa: empacotador do Panda3D

`python setup.py build_apps` (via `direct.dist`) é o empacotador oficial do
Panda3D e produz binários menores. Ele lida bem com o Panda3D, mas tem
dificuldade com as *wheels* binárias do MediaPipe e do OpenCV. Se você
quiser tentar, comece pelo `setup.py` com `gui_apps`, `include_modules` e
`package_data_dirs` para `mediapipe` e `cv2`. O caminho suportado deste
projeto é o PyInstaller.

## Problemas comuns de build

| Sintoma | Causa provável | Solução |
|---|---|---|
| `ImportError: attempted relative import with no known parent package` | a entrada apontou para `app/main.py` | use `build/launcher.py` (já é o padrão do spec) |
| O `.exe` fecha na hora | falta um dado de dependência | rode a partir do `cmd` para ver o traceback; confira `%LOCALAPPDATA%\BodyDash\logs` |
| `Nenhum backend do MediaPipe disponivel` | pesos não empacotados | `--selftest`; confira se o `collect_all("mediapipe")` rodou sem erro |
| `Could not open window` | driver OpenGL antigo | atualize o driver de vídeo |
| Build gigante | excludes não aplicaram | confirme que `EXCLUDED_PREFIXES` está no `excludes` do `Analysis` |
| Antivírus apaga o `.exe` | falso positivo comum com PyInstaller | adicione exceção, ou assine o executável |
