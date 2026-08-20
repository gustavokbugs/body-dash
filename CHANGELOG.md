# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [1.1.0] — 2026-08-20

Renomeado de FitRunner para **BodyDash**.

### Adicionado

- **Tela Câmera** (menu e configurações): lista as webcams detectadas,
  marca a que o jogo considera melhor, permite trocar em tempo real e
  mostra o enquadramento ao vivo com o esqueleto sobreposto.
- **Imagem da câmera durante o jogo**, em miniatura no canto. Tamanho
  (desligada/pequena/média/grande), canto e esqueleto configuráveis.
- Preview ao vivo também na tela de calibração.
- `build/build_windows_from_linux.sh`: gera e valida o `.exe` a partir do
  Linux, usando um CPython de Windows sob Wine.
- `bodydash.tools.screenshots`: regenera as capturas da documentação pelo
  renderizador offscreen, com o mesmo caminho de código do jogo.
- Fonte DejaVuSans embutida no pacote.

### Corrigido

- **Carregamento de arquivos no Windows.** O Panda3D não aceita caminhos do
  sistema operacional: `C:\Windows\Fonts\segoeui.ttf` é recusado porque a
  barra invertida é escape. Isso derrubava silenciosamente a fonte com
  acentos — a interface é toda em português — e derrubaria também os
  efeitos sonoros e as imagens dos gráficos, que ficam na pasta de dados do
  jogador. Agora toda carga de disco passa por `app/panda_paths.py`, com
  teste de guarda.
- Agachamento deixa de "pular" para cima e para baixo enquanto o jogador
  continua agachado: eventos repetidos de SQUAT agora seguram a pose.
- Perda de rastreamento não adianta mais o cronômetro das fases por tempo.
- A piscada de invulnerabilidade avançava três vezes por quadro.
- Rótulos longos em Configurações invadiam a coluna da direita.
- `PlayerState.target_lane` deixa de ser um método enxertado na classe.

## [1.0.0] — 2026-08-20

Primeira versão. MVP completo conforme o PRD.

### Adicionado

**Jogo**
- Runner em primeira pessoa com 3 faixas persistentes e avanço automático.
- Modo **Endless** com dificuldade e velocidade progressivas.
- **Campanha** de 10 fases, alternando objetivo por distância e por tempo,
  com desbloqueio linear.
- **Tutorial jogável**: o mundo congela diante de cada obstáculo, mostra a
  instrução e só continua com o movimento correto. Pode ser pulado e
  repetido. Nunca termina em Game Over.
- 3 vidas, invulnerabilidade curta após cada colisão, Game Over na terceira.
- Score por distância e por desvio, com combo e multiplicador até 8x.

**Obstáculos**
- Bloco de altura total (trocar de faixa), barreira baixa (saltar) e
  barreira alta (agachar), incluindo paredes mistas e combinações.
- Gerador híbrido: 22 padrões desenhados à mão + composição procedural.
- **Provador de solubilidade**: nenhum trecho entra na pista sem ser
  provado vencível na velocidade máxima, considerando tempo de reação,
  troca de faixa, preparação e recuperação da ação vertical — e o estado em
  que o trecho anterior deixou o jogador.

**Pose**
- `PoseProvider` como fronteira única entre câmera e gameplay.
- MediaPipe Pose com suporte às duas APIs (legada e Tasks).
- Reconhecimento de `LEFT_STEP`, `RIGHT_STEP`, `JUMP`, `SQUAT`, `SQUAT_END`,
  `STEP`, `RUNNING`, `TRACKING_LOST` e `TRACKING_RECOVERED`.
- Suavização 1-Euro, histerese, *debounce* e limiares adaptativos.
- Calibração rápida (perfil novo) e completa (Configurações / `F5`).
- Detecção, pontuação e seleção automática de webcam, com troca manual.
- Perda de tracking pausa o jogo e retoma com contagem regressiva.
- Locomoção por corrida parada — **experimental**, desligada por padrão,
  e incapaz de prejudicar o Modo Automático.

**Dados**
- SQLite em WAL com migrações versionadas, backup rotativo e recuperação
  automática de banco corrompido.
- Perfis com histórico de peso; exclusão exige confirmação.
- Histórico completo com filtros por período e modo, exclusão individual e
  8 gráficos.
- Motor de métricas: passos (detectados ou estimados), cadência, calorias,
  velocidades, saltos, agachamentos, movimentos laterais, combo.
- `settings.json` com escrita atômica e `.bak`.

**Apresentação**
- Fluxo splash → inicialização → seleção de perfil → menu.
- HUD com vidas, score, distância, velocidade, combo, faixa e objetivo.
- Efeitos sonoros sintetizados na primeira execução (sem assets binários).
- Modo debug (`F3`) com landmarks, limiares, estado, FPS e latência.
- Fonte do sistema quando disponível, com remoção de acentos como plano B.

**Qualidade**
- 200 testes automatizados (~25 s), sem webcam, tela, GPU ou internet.
- `tools/simulate`: autopilot valida o balanceamento em lote.
- `tools/smoke`: 32 verificações ponta a ponta na aplicação real.
- `--diagnose`, `--selftest` e `--list-cameras`.
- Build Windows automatizada (`build\build.bat`), com testes e smoke como
  portões.

### Notas técnicas

- `mediapipe` fixado em `<0.10.30` de propósito: essa linha embute os pesos
  de pose, garantindo funcionamento sem internet.
- Bundle reduzido de 920 MB para 480 MB excluindo JAX/SciPy/TensorFlow, que
  a *wheel* do MediaPipe arrasta mas a estimativa de pose não usa.

### Corrigido durante o desenvolvimento

- Reconhecedor tratava "nenhum quadro novo neste *tick* de render" como
  perda de tracking — o que acontece o tempo todo, já que o render roda mais
  rápido que a câmera.
- Trechos de obstáculos eram validados isoladamente e ficavam injustos
  quando encadeados; o gerador agora carrega o estado de saída do trecho
  anterior.
- O provador subestimava o tempo em que o jogador fica comprometido depois
  de um agachamento ou salto iniciado tarde.
- O bônus experimental de corrida podia ultrapassar a velocidade na qual os
  obstáculos haviam sido provados.
- O contador de passos inflava a cadência ao tratar o sinal contínuo
  `RUNNING` como um passo por quadro, e estimava passos a partir da
  distância *virtual* percorrida.
- A lição de passo à esquerda do tutorial exigia dois passos, mas mostrava
  a instrução de um só.
