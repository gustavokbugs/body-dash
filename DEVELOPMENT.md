# Desenvolvimento

## Ambiente

Requer Python 3.11 (64 bits).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .
```

No Windows há um atalho: `scripts\install_windows.bat`.

## Executando

```bash
python -m bodydash                    # jogo normal
python -m bodydash --windowed --debug # janela + modo debug ligado
python -m bodydash --no-pose          # sem câmera, só teclado
python -m bodydash --fake-pose        # corpo sintético, sem webcam
python -m bodydash --headless --smoke-frames 300   # CI
python -m bodydash --list-cameras
python -m bodydash --diagnose
python -m bodydash --selftest
python -m bodydash --data-dir /tmp/kr # pasta de dados isolada
```

`--data-dir` (ou a variável `BODYDASH_HOME`) é a forma de brincar sem
tocar no seu perfil real.

## Ferramentas headless

```bash
# Simulador de balanceamento: o autopilot joga N seeds e reporta
python -m bodydash.tools.simulate --seeds 20 --distance 5000
python -m bodydash.tools.simulate --levels
python -m bodydash.tools.simulate --seeds 10 --running

# Teste ponta a ponta da aplicação real, sem tela e sem webcam
python -m bodydash.tools.smoke
```

## Onde mexer

| Quero... | Arquivo |
|---|---|
| Ajustar velocidade, salto, vidas, pontuação | `core/constants.py` |
| Criar um padrão de obstáculos | `core/patterns.py` |
| Mudar as regras de composição procedural | `core/generation.py` |
| Mudar o que conta como "vencível" | `core/solver.py` |
| Mudar as fases | `core/levels.py` |
| Mudar como um movimento é detectado | `pose/recognizer.py` |
| Mudar as grandezas corporais | `pose/features.py` |
| Mudar o visual da pista | `app/world.py` |
| Mexer nos menus | `app/screens.py` (widgets em `app/widgets.py`) |
| Adicionar um som | `app/audio.py` (`VOICES`) |
| Adicionar um gráfico | `app/charts.py` |

### Regras de ouro

1. **`core/` não importa Panda3D, MediaPipe, OpenCV nem toca o disco.** É o
   que mantém o jogo testável. Se você precisa de algo do mundo externo
   dentro do `core`, provavelmente ele deveria entrar como um evento.
2. **Gameplay nunca vê landmark.** Novos movimentos entram como novos
   valores de `MovementType` em `core/events.py`.
3. **Todo obstáculo passa pelo provador.** Não adicione um caminho que
   coloque geometria na pista sem passar por `_validate`.
4. **Qualquer mudança de balanceamento roda o `simulate`.** Se o autopilot
   passa a levar dano, a mudança tornou o jogo injusto, não difícil.

## Adicionando um padrão de obstáculos

```python
# core/patterns.py
Pattern(
    "meu_padrao",
    (
        (0.0,  {0: B, 2: B}),   # blocos nas laterais, centro livre
        (24.0, {1: L}),         # barreira baixa no centro: saltar
    ),
    difficulty=0.45,
    tags=("lane", "jump"),
)
```

Rode `pytest tests/test_generation.py -k library` — o teste falha se o
padrão não for vencível na velocidade máxima (incluindo o bônus de
corrida). Se falhar, aumente o espaçamento entre os passos.

## Adicionando um movimento

1. Um valor novo em `MovementType` (`core/events.py`).
2. Detecção em `pose/recognizer.py`, com histerese e *debounce*.
3. Se ele muda o personagem, trate em `PlayerController.handle`.
4. Se ele precisa de limiar próprio, adicione o campo em `Calibration` e
   meça-o em `CalibrationSession._compute`.
5. Uma ação em `pose/synthetic.py` para poder testá-lo sem webcam.
6. Testes em `tests/test_pose.py` (detecta uma vez, não dispara parado).

## Modo debug

`F3` no jogo, ou `--debug` na linha de comando. Mostra landmarks,
confiança, todos os limiares em vigor, o estado da sessão, FPS e latência.
É a primeira coisa a abrir quando "o pulo não está pegando".

## Estilo

- Português sem abreviação nas mensagens ao jogador; comentários e
  docstrings em inglês.
- Textos de interface passam por `fonts.tr()`, que remove acentos quando
  nenhuma fonte TrueType do sistema está disponível.
- Sem dependências novas sem uma boa razão: a build já tem 480 MB.
- Nada de `print` no código do jogo — use `logging`.
