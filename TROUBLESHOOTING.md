# Solução de problemas

## Primeiro passo, sempre

```bat
scripts\diagnose.bat
```

ou, na build pronta:

```bat
BodyDash.exe --diagnose
BodyDash.exe --selftest
BodyDash.exe --list-cameras
```

E abra o log:

```
%LOCALAPPDATA%\BodyDash\logs\bodydash.log
```

---

## Câmera

### "Câmera indisponível" / "Nenhuma webcam encontrada"

1. Feche Zoom, Teams, Meet, OBS, Discord — no Windows a webcam costuma ser
   exclusiva de um aplicativo por vez.
2. Configurações do Windows → Privacidade e segurança → **Câmera**: ative
   "Permitir que os aplicativos da área de trabalho acessem sua câmera".
3. `BodyDash.exe --list-cameras`. Se a lista sair vazia, o problema é do
   Windows/driver, não do jogo — teste no app **Câmera** do Windows.
4. Notebooks com webcam física desligada por tecla de função (`Fn`) ou
   tampa deslizante.
5. Você ainda pode jogar pelo teclado: o jogo avisa e continua.

### A câmera errada foi escolhida

Configurações → Câmera → escolha na lista. O jogo pontua as câmeras por
resolução e taxa de quadros e escolhe a melhor, o que às vezes não é a que
você quer (por exemplo, uma câmera virtual do OBS).

### A imagem está espelhada / os lados estão trocados

Configurações → **Inverter lados (câmera espelhada)**. Alguns drivers já
entregam a imagem espelhada.

---

## Movimentos

### O passo lateral não é detectado

- Você precisa estar **inteiro** no quadro, da cabeça aos pés. Afaste-se
  para 2–3 m.
- `F3` e observe a linha `offset`: ela deve passar do valor de `limiar`
  quando você dá o passo. Se ela quase não se mexe, o quadro está apertado
  ou os quadris estão ocultos.
- Faça a **calibração completa** (Configurações → Recalibrar agora, ou
  `F5`): ela mede a amplitude real do *seu* passo.
- Roupas muito largas atrapalham a detecção dos quadris.

### O salto não é detectado

- O jogo exige que **os dois pés** saiam do chão — é isso que impede que
  correr parado vire uma chuva de saltos.
- `F3`, linha `subida`: precisa passar do limiar de salto **e** a `vel`
  precisa passar do segundo valor. Um pulo "de calcanhar" não passa.
- Se seus pés saem do quadro, o jogo perde a referência: afaste-se.

### O agachamento não é detectado

- `F3`, linha `agacham.`: agache até o valor passar do limiar. Agache
  **para baixo**, dobrando os joelhos — inclinar o tronco para frente não
  conta (é um movimento diferente e pior para as costas).
- Calibração completa ajusta o limiar à sua profundidade natural.

### Um movimento dispara duas ou três vezes

Normalmente é um limiar baixo demais por calibração feita em movimento.
Refaça a calibração **parado** na etapa neutra.

### "TRACKING PERDIDO" no meio da partida

- Alguém entrou no quadro: o MediaPipe segue uma pessoa por vez.
- Você saiu do enquadramento — o mais comum ao saltar num quadro apertado.
- Contraluz forte (janela atrás de você). Vire-se ou feche a cortina.
- O jogo pausa sozinho e retoma com contagem regressiva quando te encontra.

---

## Desempenho

### O jogo está travando ou a resposta demora

1. `F3` e olhe `render fps`, `pose fps` e `latencia`. O alvo é render acima
   de 60, pose perto de 30, latência abaixo de 40 ms.
2. Se `pose fps` está baixo: Configurações → **Resolução de inferência** →
   `288 (rápido)`.
3. O jogo já reduz a qualidade sozinho sob carga; `degradado` no debug
   mostra quantas vezes isso aconteceu.
4. Feche navegadores com muitas abas — o MediaPipe usa CPU.
5. Se `render fps` está baixo mas `pose fps` está bom, o gargalo é a GPU:
   reduza a resolução da janela ou atualize o driver de vídeo.

### O jogo abre e fecha na hora

Rode pelo `cmd` para ver o erro e confira o log. Causas comuns: driver
OpenGL antigo (atualize o vídeo) ou antivírus removendo arquivos da pasta.

---

## Áudio

Sem som não é bug fatal: se o dispositivo de áudio não abrir, o jogo
registra o aviso e continua. Confira Configurações → Efeitos sonoros e o
volume. Os `.wav` são gerados na primeira execução em
`%LOCALAPPDATA%\BodyDash\sfx`; apague a pasta para forçar a regeração.

---

## Dados

### Perdi meus perfis / o jogo abriu vazio

O banco pode ter sido detectado como corrompido e restaurado de backup — ou
começado do zero se nenhum backup estava íntegro. Confira:

```
%LOCALAPPDATA%\BodyDash\backups\
%LOCALAPPDATA%\BodyDash\bodydash.sqlite3.corrupt-*
```

Para restaurar manualmente, feche o jogo, apague `bodydash.sqlite3` e
copie o backup mais recente por cima com esse nome.

### "Arquivo de dados da versão N é mais novo que o jogo"

Você abriu dados criados por uma versão mais recente. Atualize o jogo; ele
se recusa a abrir em vez de corromper seu histórico.

### Os gráficos não aparecem

Precisam de pelo menos uma partida salva. Se continuarem vazios, veja no
log erros do matplotlib e confira `%LOCALAPPDATA%\BodyDash\charts`.

---

## Acentos aparecem errados ou faltando

O jogo procura uma fonte TrueType do sistema (Segoe UI, Calibri, Arial). Se
não encontra nenhuma, remove os acentos automaticamente — "Histórico" vira
"Historico". É estético e não afeta o jogo.

---

## Roteiro de teste manual

O que a suíte automatizada não consegue cobrir. Faça isso antes de
distribuir uma build:

1. `--diagnose` e `--selftest` passam.
2. `--list-cameras` lista a webcam certa.
3. Criar perfil → calibração rápida → tutorial completo pela câmera.
4. Endless: trocar de faixa nos dois sentidos, saltar, agachar.
5. Tomar 3 colisões de propósito e conferir a tela de resultados.
6. Vencer a fase 1 (distância) e a fase 2 (tempo); ver a fase 3 desbloquear.
7. Histórico: filtros, gráficos, excluir uma partida.
8. Configurações: trocar de câmera, inverter lados, mudar volume,
   recalibração completa.
9. `F3` em partida: esqueleto e miniatura da câmera aparecem.
10. Sair do quadro por 2 s e voltar: pausa e retomada.
11. Fechar e reabrir: perfil, calibração, histórico e progresso intactos.
12. Ligar o Modo Corrida e conferir que a velocidade **aumenta** com
    joelhos altos e nunca fica abaixo do automático.

---

## Reportando um problema

Inclua:

- a saída de `--diagnose` e de `--selftest`;
- `%LOCALAPPDATA%\BodyDash\logs\bodydash.log`;
- uma foto do painel `F3` durante o problema;
- modelo da webcam, GPU e versão do Windows;
- como está o espaço físico (distância da câmera, iluminação).
