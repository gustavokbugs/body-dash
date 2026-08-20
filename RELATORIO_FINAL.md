# Relatório final — BodyDash 1.0.0

Conforme pedido pelo prompt mestre, o relatório separa o que foi
**validado**, o que é **experimental**, o que **não foi implementado** e as
**limitações conhecidas**.

---

## 1. Validado

Verificado automaticamente, de forma reprodutível, sem webcam, tela, GPU ou
internet.

### Suíte de testes — 200 testes, ~25 s

```
pytest -q     →  200 passed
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

### Smoke test ponta a ponta — 32/32

`python -m bodydash.tools.smoke` constrói o aplicativo **real**
(renderizando *offscreen*, com corpo sintético) e percorre exatamente o
critério de MVP do PRD:

```
perfil → calibração → tutorial → Endless → movimentos pela câmera →
obstáculos → vidas/Game Over → fase de distância → fase de tempo →
resultados → histórico + gráficos → fechar e reabrir sem perder dados →
recalibração
```

### Empacotamento

O `.spec` do PyInstaller foi **executado de verdade** e o binário gerado foi
testado:

```
--selftest      → backend de pose criado, inferência real executada
--smoke-frames  → 300 quadros, chega à seleção de perfil
tamanho         → 480 MB (era 920 MB antes de excluir JAX/SciPy/TensorFlow)
```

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

### A build Windows não pôde ser gerada aqui — e por quê

**Esta é a limitação mais importante do entregável.** O desenvolvimento
ocorreu num contêiner Linux. Não existe forma confiável de produzir um
`.exe` do PyInstaller para Windows a partir do Linux (o *bootloader* e as
DLLs são específicos da plataforma).

O que foi feito no lugar:

- o `.spec` foi **executado de verdade** e corrigido até funcionar — foi
  assim que apareceram o problema do ponto de entrada com imports
  relativos, a falta dos dados do MediaPipe e os 450 MB de JAX/SciPy;
- o binário resultante foi **executado e testado** (`--selftest` roda uma
  inferência de pose real);
- `build\build.bat` roda testes e smoke **antes** de empacotar, então um
  build que passe já vem validado.

**O que resta para você:** rodar `build\build.bat` numa máquina Windows com
Python 3.11. Deve ser uma única execução, sem edição de arquivos.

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
| Acentos dependem de fonte do sistema | Se nenhuma TrueType for encontrada, os acentos são removidos automaticamente. No Windows a Segoe UI sempre existe. |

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
| Build Windows de ponta a ponta | ⚠️ **script pronto e `.spec` validado por execução real; falta rodar em Windows** |
| A IA testar, diagnosticar e corrigir antes de declarar pronto | ✅ 200 testes, 32 verificações ponta a ponta, 20 seeds de autopilot, 7 bugs encontrados e corrigidos |
