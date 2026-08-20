# Arquitetura

## 1. Decisão de stack

| Camada | Escolha | Por quê |
|---|---|---|
| Linguagem | **Python 3.11** | É a única linguagem em que MediaPipe, OpenCV e um motor 3D maduro convivem sem *bindings* artesanais. Encurta drasticamente o ciclo implementar → testar → corrigir. |
| Motor 3D / janela / áudio | **Panda3D 1.10** | Motor maduro, licença BSD, `pip install panda3d`, roda bem em GPU modesta, traz DirectGUI (menus), áudio, e — decisivo — suporta renderização *offscreen* (`window-type offscreen`), o que permite testar a aplicação inteira sem tela nem GPU. |
| Pose estimation | **MediaPipe Pose** (landmarks 2D + análise temporal) | Exigido pelo PRD. Roda em CPU, sem internet. |
| Captura | **OpenCV (`cv2.VideoCapture`)** | Enumeração e captura de webcam multiplataforma; no Windows usa DirectShow, que abre bem mais rápido que MSMF. |
| Persistência | **SQLite (WAL)** | Preferência do PRD. Transações atômicas e resistentes a queda de energia sem código artesanal de escrita segura. |
| Gráficos | **matplotlib (backend Agg)** | Renderiza PNG sem toolkit gráfico; o jogo carrega o PNG como textura. |
| Testes | **pytest** | 200 testes, suíte completa em ~23 s. |
| Build Windows | **PyInstaller** (spec versionado) | Empacota Panda3D + MediaPipe + OpenCV numa pasta autocontida. |

### Alternativas descartadas

- **Unity / Unreal**: exigiria ponte C#/C++ ↔ Python para o MediaPipe e não permitiria a suíte de testes headless que sustenta a garantia de "nunca gerar cenário impossível".
- **Ursina**: é Panda3D com açúcar sintático, mas dificulta o modo offscreen e a API muda com frequência.
- **`direct.dist.build_apps`** (empacotador oficial do Panda3D): ótimo para Panda3D puro, frágil com as *wheels* binárias do MediaPipe. Documentado em BUILD.md como alternativa.
- **Reconstrução 3D estilo Kinect**: proibida no MVP pelo PRD, e desnecessária — a colisão usa o estado do personagem virtual, não o corpo real.

### Fixação de versão do MediaPipe (importante)

`requirements.txt` fixa `mediapipe>=0.10.9,<0.10.30`. A partir da 0.10.30 o
módulo legado `mediapipe.solutions.pose` foi removido em favor da **Tasks
API**, que exige um arquivo `.task` externo baixado da internet. A linha
antiga embute `pose_landmark_full.tflite` na própria *wheel*, portanto o
jogo funciona **sem nenhum acesso à rede**, como o PRD exige.

O código suporta as duas APIs (`pose/backends.py`); se você instalar uma
versão nova, rode `scripts/fetch_model.py` uma vez com internet para
embutir o modelo na build.

---

## 2. Princípio de projeto: um núcleo puro

O coração do jogo (`bodydash/core/`) **não importa Panda3D, MediaPipe,
OpenCV, nem toca o disco**. É Python puro e determinístico.

Consequências práticas:

- a partida inteira pode ser simulada em qualquer *frame rate*, sem janela;
- o *autopilot* consegue jogar milhares de quilômetros em segundos, o que
  transforma "os obstáculos são justos?" numa pergunta **testável**;
- um `FakePoseProvider` sintético substitui a webcam nos testes;
- trocar de motor gráfico não tocaria em nenhuma regra de jogo.

```
bodydash/
├── core/            simulação pura (sem I/O, sem engine)
│   ├── constants.py     todos os números ajustáveis, em metros e segundos
│   ├── events.py        MovementEvent / GameEvent — o contrato do sistema
│   ├── player.py        máquina de estados do personagem
│   ├── obstacles.py     modelo de obstáculo e de "parede" (grupo)
│   ├── patterns.py      biblioteca de padrões desenhados à mão
│   ├── solver.py        PROVA de que um trecho é vencível
│   ├── generation.py    gerador híbrido (biblioteca + procedural + prova)
│   ├── collision.py     caixas: faixa × altura × profundidade
│   ├── score.py         score e combo
│   ├── levels.py        modos, campanha e curvas de dificuldade
│   ├── metrics.py       motor de métricas fitness (estimativas)
│   ├── tutorial.py      tutorial jogável com congelamento
│   └── session.py       GameSession: orquestra tudo acima
├── pose/            câmera → landmarks → eventos abstratos
│   ├── provider.py      interface PoseProvider + PoseFrame (o "porto")
│   ├── backends.py      MediaPipe legado ou Tasks, atrás de uma interface
│   ├── mediapipe_provider.py  thread de captura + inferência + adaptação de carga
│   ├── camera.py        enumeração, pontuação e abertura de webcams
│   ├── features.py      grandezas corporais derivadas dos landmarks
│   ├── filters.py       1-Euro, derivada suavizada, média móvel
│   ├── calibration.py   calibração rápida e completa, limiares por pessoa
│   ├── recognizer.py    MovementRecognizer: histerese, debounce, adaptação
│   ├── synthetic.py     esqueleto sintético (corpo virtual)
│   └── fake_provider.py PoseProvider sem hardware
├── data/            persistência local
│   ├── paths.py         onde tudo mora
│   ├── db.py            SQLite: schema, migrações, backup, recuperação
│   ├── profiles.py      perfis, calibração, histórico de peso, progresso
│   ├── runs.py          partidas, filtros, agregados, recordes
│   └── config.py        settings.json com escrita atômica e .bak
├── app/             apresentação (única camada que conhece Panda3D)
│   ├── main.py          CLI e ponto de entrada
│   ├── game_app.py      ShowBase, telas, input, laço principal
│   ├── world.py         cena 3D, câmera em primeira pessoa, pooling
│   ├── hud.py           vidas, score, distância, combo, objetivo
│   ├── screens.py       todas as telas de menu
│   ├── widgets.py       fábricas DirectGUI
│   ├── fonts.py         fonte do sistema + remoção de acentos como plano B
│   ├── debug_overlay.py modo debug (F3)
│   ├── charts.py        gráficos do histórico
│   └── audio.py         efeitos sonoros sintetizados
├── diagnostics/
│   ├── logging_setup.py log rotativo + relatório de ambiente
│   └── autopilot.py     bot que joga — ferramenta de validação
└── tools/
    ├── smoke.py         teste ponta a ponta da aplicação real, headless
    └── simulate.py      simulador de balanceamento em lote
```

---

## 3. Fluxo obrigatório

```
Camera ──▶ PoseProvider ──▶ MovementRecognizer ──▶ MovementEvent
                                                        │
                                                        ▼
                                             PlayerController ──▶ GameWorld
```

Concretamente, uma vez por quadro em `BodyDashApp._tick`:

1. `provider.poll()` devolve o `PoseFrame` mais recente **ou `None`** — o
   laço de render roda mais rápido que a câmera, e "sem quadro novo" é o
   caso normal, não perda de tracking.
2. `recognizer.update(frame, now)` devolve uma lista de `MovementEvent`
   (`LEFT_STEP`, `RIGHT_STEP`, `JUMP`, `SQUAT`, `SQUAT_END`, `STEP`,
   `RUNNING`, `TRACKING_LOST`, `TRACKING_RECOVERED`).
3. Se o teclado estiver habilitado, seus eventos entram na **mesma lista** —
   o gameplay não sabe de onde veio o movimento.
4. `session.update(dt, events)` avança a simulação.
5. `world.update(...)` e `hud.update(...)` apenas *desenham* o resultado.

O gameplay nunca vê um landmark. É isso que torna o `FakePoseProvider`
suficiente para testar o jogo inteiro.

---

## 4. Pose: dos landmarks aos eventos

### Grandezas normalizadas pelo corpo (`features.py`)

| Grandeza | Definição | Uso |
|---|---|---|
| `hip_x` | ponto médio dos quadris | deslocamento lateral |
| `body_y` | ponto médio entre ombros e quadris | **um único sinal** para salto (sobe) e agachamento (desce) |
| `torso` | distância vertical ombro→quadril | unidade de normalização |
| `shoulder_width` | largura dos ombros na imagem | unidade lateral |
| `ankle_left_y` / `ankle_right_y` | tornozelos separados | distinguir salto (os dois pés sobem) de corrida (um de cada vez) |
| `knee_left_y` / `knee_right_y` | joelhos | detecção de corrida parada |

Tudo é dividido por `torso` ou `shoulder_width`, então a distância até a
câmera e a altura da pessoa deixam de importar.

### Regras de reconhecimento (`recognizer.py`)

- **Lateral**: zona `{-1, 0, +1}` com **histerese** (entra em
  `step_threshold`, só sai em `step_release`) e *debounce* de 200 ms. O
  evento dispara na *transição* centro→lado, então um passo é um passo.
- **Salto**: `body_y` sobe além do limiar **e** a velocidade vertical passa
  do mínimo **e os dois tornozelos** subiram. Essa última condição é o que
  impede que correr parado vire uma chuva de saltos.
- **Agachamento**: `body_y` desce além do limiar; enquanto o jogador
  permanece baixo o evento `SQUAT` é reemitido (mantém o agachamento), e
  `SQUAT_END` sai quando ele volta.
- **Corrida (experimental)**: picos alternados de elevação de joelho geram
  `STEP`; a cadência resultante vira `RUNNING` com uma intensidade 0..1.
- **Tracking**: `TRACKING_LOST` só ocorre depois de `lost_grace` **sem
  nenhum quadro utilizável**; um quadro ruim isolado ou um *tick* sem
  quadro novo não contam.
- **Limiares adaptativos**: enquanto o jogador está em postura neutra, o
  centro lateral e a referência vertical derivam devagar em direção à
  postura real dele, absorvendo o "andar pelo cômodo" de uma sessão longa.

### Suavização

1-Euro (`filters.py`): filtra forte quando o sinal está parado e quase não
atrasa quando o jogador se move — exatamente o compromisso que um jogo de
reação precisa.

### Calibração (`calibration.py`)

- **Rápida** (~2 s, antes do menu para um perfil novo): mede só a postura
  neutra; os limiares ficam nos padrões relativos ao corpo.
- **Completa** (Configurações ou `F5`): neutro + um passo para cada lado +
  um salto + um agachamento. Cada limiar vira uma fração da amplitude que
  **aquela pessoa** produziu.
- A qualidade da calibração (visibilidade × estabilidade) é guardada junto,
  e é ela que embasa a sugestão de recalibrar.

---

## 5. Geração de obstáculos: variedade com garantia

Três camadas, nessa ordem:

1. **Biblioteca de padrões** (`patterns.py`) — 22 trechos desenhados à mão,
   cada um com uma dificuldade de 0 a 1.
2. **Composição procedural** (`generation.py`) — paredes aleatórias sob
   regras estruturais: nunca três blocos; uma parede de 3 faixas é
   uniformemente baixa ou alta (uma ação vertical resolve); no máximo um
   bloco em paredes mistas.
3. **Prova de solubilidade** (`solver.py`) — **toda** candidata, venha de
   onde vier, precisa ser *provada* vencível antes de entrar na pista.

### O provador

O jogador é modelado como `(faixa, instante em que fica livre)`. Andando
os grupos da frente para trás e guardando, para cada faixa, o menor
instante alcançável, obtém-se uma busca de alcançabilidade **exata** (o
espaço de estados tem só 3 faixas e o tempo é monótono).

Uma transição para o grupo *i* é viável quando o tempo disponível cobre:

```
reação (0,45 s) + deslocamento lateral + preparação vertical + margem (0,12 s)
```

e o jogador continua comprometido depois de atravessar por
`duração_da_ação − preparação + recuperação` (0,66 s para salto, 0,64 s
para agachamento — o pior caso, em que a ação foi iniciada o mais tarde
possível).

Três detalhes que só apareceram porque o *autopilot* rodava a suíte:

- **Continuidade entre trechos.** Validar cada trecho isoladamente não
  basta: um trecho que começa com troca de faixa é injusto se o anterior
  deixou o jogador aterrissando de um salto na ponta oposta. O gerador
  guarda o *estado de saída* do trecho anterior e valida o seguinte a
  partir dele.
- **Espaçamento adaptativo.** O início do próximo trecho é empurrado para
  frente conforme a velocidade e o tempo de recuperação. Isso derrubou a
  taxa de rejeição de ~80% para ~13% e eliminou os *fallbacks*.
- **Teto de velocidade.** A locomoção experimental de corrida pode somar
  4 m/s. O gerador recebe esse teto e prova os trechos na velocidade
  máxima real, então ligar a corrida não torna injusto um trecho já criado.

Se, ainda assim, 12 tentativas falharem, o gerador emite um obstáculo
único trivial bem à frente. Na prática isso nunca acontece (0 *fallbacks*
em 60 km simulados), mas o caminho existe.

### Colisão

Caixa contra caixa em três eixos: profundidade (posição na pista), lateral
(**X contínuo**, então uma troca de faixa pela metade realmente raspa) e
vertical (pés/topo do personagem contra o vão do obstáculo). Sempre contra
o **estado do personagem virtual**, nunca contra o corpo real.

---

## 6. Persistência

- SQLite em modo **WAL** com `synchronous=FULL`.
- `PRAGMA integrity_check` na abertura; se falhar, o arquivo quebrado é
  preservado como `*.corrupt-<timestamp>` e o backup íntegro mais recente é
  restaurado automaticamente. Sem backup utilizável, o jogo começa limpo em
  vez de se recusar a abrir.
- Backup rotativo (5 cópias) a cada abertura bem-sucedida.
- Migrações versionadas (`SCHEMA_VERSION`, dicionário `MIGRATIONS`). Abrir
  um arquivo de versão **mais nova** que o jogo é recusado com mensagem
  clara, em vez de corromper dados.
- `settings.json` é escrito de forma atômica (temporário + `fsync` +
  `os.replace`) com um `.bak`; um JSON corrompido cai no `.bak` e, se este
  também falhar, nos padrões.

---

## 7. Desempenho

Alvo de referência: Ryzen 7 5800H, GTX 1650 4 GB, 24 GB.

- A captura e a inferência rodam numa **thread separada**; o laço de render
  só lê o resultado mais recente e **nunca espera**.
- A imagem é reduzida a `inference_width` (480 px por padrão) antes da
  inferência — resolução que não muda a precisão da pose e corta o custo.
- **Controle adaptativo de carga**: se a inferência estourar o orçamento
  por ~20 quadros seguidos, a resolução cai para 384 e depois 288 px; só
  então o modelo mais leve é considerado, e apenas se os pesos já
  estiverem em disco (o jogo nunca baixa nada).
- A cena recicla nós: 6 ladrilhos de chão, 52 pilares e um *pool* de 48
  obstáculos, independentemente da distância percorrida.
- `dt` é limitado a 100 ms, então uma travada do sistema não teleporta o
  jogador para dentro de um obstáculo.

---

## 8. Diagnóstico

`F3` abre o modo debug: FPS de render e de pose, latência da inferência,
backend ativo, câmera, estado do tracking, visibilidade, deslocamento
lateral, subida/descida do corpo, elevação de joelhos, cadência, todos os
limiares em vigor, estado da sessão, faixa, vertical, vidas, score, combo,
velocidade, dificuldade, estatísticas do gerador, últimos eventos, o
esqueleto desenhado e a imagem da câmera.

Fora do jogo: `--diagnose` (relatório de ambiente), `--selftest` (cria o
backend de pose e roda uma inferência) e `--list-cameras`.
