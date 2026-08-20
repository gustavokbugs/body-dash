# Relatório final — BodyDash 1.1.0

Conforme pedido pelo prompt mestre, o relatório separa o que foi
**validado**, o que é **experimental**, o que **não foi implementado** e as
**limitações conhecidas**.

---

## 1. Validado

Verificado automaticamente, de forma reprodutível, sem webcam, tela, GPU ou
internet.

### Suíte de testes — 206 testes, ~25 s

```
pytest -q     →  206 passed
```

| Área | O que ficou provado |
|---|---|
| Máquina de estados do jogador | troca e permanência na faixa, limites da pista, arco do salto, agachamento e liberação antecipada, invulnerabilidade, 3 vidas, Game Over |
| Colisão | cada tipo de obstáculo contra cada postura; troca de faixa pela metade raspa; nada bate duas vezes |
| Provador de solubilidade | trecho impossível é reconhecido; velocidade e estado de entrada alteram o veredito; busca de velocidade limite é monótona |
| Geração | **toda a biblioteca é vencível na velocidade máxima incluindo o bônus de corrida**; nenhuma parede totalmente bloqueada; **a pista inteira, de ponta a ponta, é provada vencível**; determinismo por *seed*; zero *fallbacks* |
| Score e métricas | combo, multiplicador, teto e decaimento; calorias plausíveis e sensíveis a massa e intensidade; cadência sempre em faixa humana; passos não dependem da distância virtual |
| Sessão | Endless começa direto; aceleração e teto; 3 colisões encerram; pausa congela; fases de distância e de tempo; fase não é vencida sem vidas |
| Tutorial | congela e espera o movimento certo; movimento errado não libera; jogador atento termina sem dano; todas as habilidades ensinadas; pode ser pulado e repetido; nunca termina em Game Over |
| Pose | cada movimento detectado **exatamente uma vez**; robusto a ruído nos landmarks (σ até 0,008); correr parado não vira salto; parado não gera nada; perda e recuperação de tracking; **quadro ausente ≠ perda de tracking**; inversão lateral |
| Persistência | CRUD de perfis com validação; calibração e JSON corrompido; histórico de peso; exclusão com confirmação; filtros; totais e recordes; **migração real de um banco v1**; schema futuro recusado; backup; **recuperação de banco corrompido**; dados sobrevivem a fechar e reabrir |
| Configurações / áudio / gráficos | escrita atômica com `.bak`; JSON corrompido cai no backup; 17 efeitos gerados e cacheados; 8 gráficos com e sem histórico |

### Autopilot — o balanceamento é uma afirmação testável

Um bot joga usando **apenas os eventos públicos de movimento**.

```
python -m bodydash.tools.simulate --seeds 20 --distance 8000
→ seeds com dano: 0/20        fallbacks: 0        rejeição: ~13%

python -m bodydash.tools.simulate --levels
→ 10/10 fases vencidas
```

Também validado com a locomoção experimental ligada (velocidade real de
21 m/s): 0 seeds com dano.

### Smoke test ponta a ponta — 44/44

`python -m bodydash.tools.smoke` constrói o aplicativo **real**
(renderizando *offscreen*, com corpo sintético) e percorre exatamente o
critério de MVP do PRD:

```
perfil → calibração → tutorial → Endless → movimentos pela câmera →
obstáculos → vidas/Game Over → fase de distância → fase de tempo →
resultados → histórico + gráficos → fechar e reabrir sem perder dados →
recalibração
```

### Câmera — seleção e imagem na tela

Coberto pelo smoke test (44/44), com provedor de pose sintético que também
produz uma imagem de câmera:

```
tela de câmera abre, lista opções e mostra a imagem ao vivo
trocar de câmera aplica na hora e reinicia o pipeline
a textura recebe pixels de verdade (320x240)
a miniatura aparece durante a partida, respeita o canto escolhido,
  pode ser desligada e some fora do jogo
```

### Empacotamento — o `.exe` foi gerado e executado

```
dist/BodyDash/BodyDash.exe → PE32+ x86-64, GUI, 455 MB
--diagnose      → Windows 10 / Python 3.11.13 / panda3d 1.10.16 /
                  mediapipe 0.10.21 / cv2 4.11.0 / pesos de pose presentes
--selftest      → backend de pose criado, inferência real executada,
                  17 efeitos sonoros gerados
--smoke-frames  → 600 quadros do jogo dentro do binário
```

Gerado por `build/build_windows_from_linux.sh`, que monta um ambiente
Windows real (CPython 3.11 de Windows + wheels `win_amd64`) sob Wine e roda
o PyInstaller ali dentro — não é cross-compile fingido, é o PyInstaller
fazendo o trabalho normal dele num Python de Windows.

---

## 2. Experimental

| Item | Situação |
|---|---|
| **Locomoção por corrida parada** | Implementada e testada com corpo sintético; **desligada por padrão**. Por construção ela só **soma** velocidade — o Modo Automático nunca fica mais lento do que seria (regra 8 do prompt). O gerador recebe o teto de velocidade correspondente, então ligá-la não torna injusto um trecho já criado. Nunca foi calibrada com uma pessoa real correndo: a relação entre cadência e ganho de velocidade é um chute educado. |
| **Backend MediaPipe Tasks** | O código suporta as duas APIs. O caminho *legado* foi executado de verdade (inclusive dentro do binário empacotado). O caminho *Tasks* foi escrito contra a API documentada mas **não pôde ser executado**: o download do modelo `.task` estava bloqueado no ambiente de desenvolvimento. |
| **Degradação adaptativa de carga** | A lógica existe e é conservadora (reduz resolução primeiro; só troca de modelo se os pesos já estiverem em disco). Nunca foi disparada de verdade, porque isso exige uma máquina real sobrecarregada. |

---

## 3. Não implementado

Explicitamente fora do MVP pelo PRD (seção Pós-MVP), e não implementado:

- corrida mais sofisticada;
- mais cenários, obstáculos e fases além dos 22 padrões e 10 fases atuais;
- música e voz (o MVP tem só efeitos sonoros, como especificado);
- dificuldade adaptativa por desempenho do jogador;
- avatares, nuvem, rankings;
- sensores de profundidade / reconstrução 3D estilo Kinect.

Decisões de escopo tomadas por mim:

- **Sem instalador** (`.msi`/NSIS): a entrega é uma pasta autocontida que
  se descompacta e roda. Um instalador acrescentaria superfície sem
  acrescentar função.
- **Sem assinatura de código**: exige um certificado pago. O SmartScreen
  vai avisar na primeira execução; está documentado em BUILD.md.
- **Sem ícone próprio**: o `.spec` usa `build/icon.ico` se existir; nenhum
  foi criado, para não inventar identidade visual.

---

## 4. Limitações conhecidas

### O binário foi gerado sob Wine, não em Windows

O `.exe` entregue é um PE32+ produzido pelo PyInstaller rodando num CPython
de Windows **sob Wine**, e validado ali (`--selftest` e 600 quadros de jogo).
Isso é muito mais forte do que "o script está pronto", mas não é idêntico a
compilar numa máquina Windows: o Wine não é o Windows. O que ainda pode
diferir na máquina real é sobretudo o que depende de driver e de hardware —
abertura da webcam por DirectShow/MSMF, OpenGL da GPU, áudio e tela cheia.

Se quiser um binário produzido em Windows nativo, `build\build.bat` faz
exatamente isso a partir do mesmo `.spec`, e roda testes e smoke antes de
empacotar.

### O que nenhum teste automatizado cobre

Todo o *pipeline* de pose foi validado contra um **corpo sintético**, não
contra pessoas reais. Isso prova que a matemática, os limiares, a histerese
e o *debounce* se comportam como projetado, e que o jogo é vencível — mas
**não** prova que:

- os limiares *parecem certos* para um corpo humano real, com roupa larga,
  iluminação ruim ou fundo bagunçado;
- a webcam abre corretamente em cada driver do Windows;
- 30 fps de inferência são atingidos no hardware alvo (a estimativa é
  15–20 ms por quadro num Ryzen 7 5800H; aqui, num contêiner de 2 vCPUs,
  foram ~60 ms);
- áudio, tela cheia, múltiplos monitores e DPI alto se comportam bem.

O roteiro de teste manual de 12 passos está em TROUBLESHOOTING.md.
**Recomendo fortemente rodá-lo antes de considerar o MVP aceito.**

### Limitações de projeto (conscientes)

| Limitação | Razão |
|---|---|
| Uma pessoa por vez no quadro | O MediaPipe Pose rastreia uma pose; outra pessoa entrando causa perda de tracking. Está documentado. |
| Calorias e passos são estimativas grosseiras | Modelo MET simples. No Modo Automático o jogador pode ficar praticamente parado, e o jogo não tem como saber. Rotulado como estimativa em todo lugar. |
| Passos vêm da elevação de joelhos, não do chão | Sem sensor de pressão não há outra forma. Quando a detecção não é confiável, o valor é marcado como "estimado". |
| Tempo de reação fixo de 0,45 s | É o número que torna a pista provadamente justa. Não se adapta a jogadores mais rápidos ou mais lentos — dificuldade adaptativa é Pós-MVP. |
| Pista sparse em alta velocidade | Consequência honesta da física: a 17 m/s um obstáculo por ~1,4 s é o que um humano consegue ler e executar. Espaçar menos seria injusto, não difícil. |
| `mediapipe` fixado em `<0.10.30` | É a última linha que embute os pesos de pose na *wheel*, garantindo funcionamento offline. Ver ARCHITECTURE.md. |
| Bundle de 480 MB | MediaPipe + OpenCV + Panda3D. Já reduzido de 920 MB. |
| Interface só em português | Não há sistema de i18n; as strings estão embutidas. |
| Uma câmera por vez | Trocar de câmera reinicia o pipeline de pose; não há preview simultâneo de várias webcams. O preview mostra a câmera **ativa**. |

---

## 5. Bugs encontrados e corrigidos durante o desenvolvimento

Vale registrar, porque mostram o que as ferramentas de validação pegaram:

1. **"Sem quadro novo" ≠ "tracking perdido".** O reconhecedor tratava cada
   *tick* de render sem quadro de câmera novo como falha de tracking. Como o
   render roda a 60–200 fps e a câmera a 30, isso significava que a
   recuperação de tracking nunca era confirmada. Encontrado pelo smoke test.
2. **Trechos justos isoladamente, injustos encadeados.** Cada trecho era
   validado do zero, ignorando que o anterior podia ter deixado o jogador
   aterrissando de um salto na faixa oposta. Encontrado pelo autopilot.
3. **O provador subestimava o tempo de comprometimento.** Um agachamento
   iniciado no limite só termina 0,64 s depois da travessia, não 0,34 s.
4. **O bônus de corrida furava a garantia.** Podia levar o jogador a 21 m/s
   em obstáculos provados a 17 m/s.
5. **Contagem de passos inflada.** O sinal contínuo `RUNNING` era contado
   como um passo por quadro (cadência de 1129 passos/min), e a estimativa de
   passos usava a distância *virtual* percorrida.
6. **A lição de passo à esquerda do tutorial exigia dois passos** mas
   mostrava a instrução de um só.
7. **Ordem de encerramento.** A tarefa do jogo continuava rodando depois do
   banco ser fechado, gerando exceção no fim da sessão.
8. **O Panda3D recusa caminhos do Windows.** A barra invertida é escape na
   sintaxe de caminhos dele, então `C:\Windows\Fonts\segoeui.ttf` nunca
   carrega. Isso derrubava silenciosamente a fonte com acentos — a interface
   é toda em português — e derrubaria também os efeitos sonoros e as imagens
   dos gráficos, que ficam na pasta de dados do jogador. **Só apareceu ao
   rodar o `.exe` de verdade**; no Linux o caminho não tem barra invertida e
   o bug fica invisível. Corrigido em `app/panda_paths.py`, com teste que
   falha se alguém adicionar uma carga de disco sem a conversão. A fonte
   passou a ir embutida no pacote, para não depender das fontes da máquina.
9. **O agachamento pulava sob o jogador.** Quem ficava agachado via o
   personagem levantar e abaixar, porque cada evento repetido de SQUAT era
   ignorado em vez de segurar a pose.
10. **Perder o rastreamento adiantava as fases por tempo.** A contagem
   regressiva de retomada era queimada no relógio da partida, então sumir da
   frente da câmera aproximava a vitória numa fase por tempo.
11. **A piscada de invulnerabilidade avançava três vezes por quadro**, uma
   por vida desenhada.

---

## 6. Checklist do critério de MVP do PRD

| Critério | Situação |
|---|---|
| Criar/selecionar perfil | ✅ validado (smoke + testes) |
| Calibrar | ✅ validado (rápida e completa) |
| Tutorial | ✅ validado |
| Endless | ✅ validado |
| Movimentos por câmera | ✅ validado com corpo sintético; **falta validar com pessoa real** |
| Obstáculos | ✅ validado, com prova de solubilidade |
| Vidas / Game Over | ✅ validado |
| Fases de distância e tempo | ✅ validado (10/10 vencíveis) |
| Resultados | ✅ validado |
| Histórico e gráficos | ✅ validado |
| Persistência após reabrir | ✅ validado |
| Recalibração | ✅ validado |
| Build Windows de ponta a ponta | ✅ **`BodyDash.exe` gerado e executado** (`--selftest` + 600 quadros); produzido sob Wine, não em Windows nativo |
| Seleção de câmera | ✅ validado (tela dedicada, troca em tempo real) |
| Imagem da câmera na tela | ✅ validado (miniatura configurável + preview na calibração) |
| A IA testar, diagnosticar e corrigir antes de declarar pronto | ✅ 206 testes, 44 verificações ponta a ponta, 20 seeds de autopilot, 11 bugs encontrados e corrigidos |
