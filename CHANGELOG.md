# Changelog

Todas as mudancas notaveis neste projeto serao documentadas neste arquivo.

O formato e baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/),
e este projeto adere ao [Versionamento Semantico](https://semver.org/lang/pt-BR/).

## [1.1.5](https://github.com/conformia-bndes/conformia-platform/compare/v1.1.4...v1.1.5) (2026-12-08)


### Corrigido

* **fuzz:** exclui de ancoragem trechos cuja forma decomposta termina em marca ([d6d3296](https://github.com/conformia-bndes/conformia-platform/commit/d6d329649dae74f1e7e7c9cc6cd95fefd5a43b5f))
* **fuzz:** exclui de ancoragem trechos cuja forma decomposta termina em marca ([b064d2a](https://github.com/conformia-bndes/conformia-platform/commit/b064d2a1a7ea4ac98839cc6c4691fa56b3c3d102))
* **harness:** serializa datas das execucoes com fuso UTC ([d7c4656](https://github.com/conformia-bndes/conformia-platform/commit/d7c4656889c17726faf6ad77fd52674dabb6b4a3))
* **harness:** serializa datas das execucoes com fuso UTC ([022015c](https://github.com/conformia-bndes/conformia-platform/commit/022015ceae8339bf7f3121053a192bdf29d452d3))

## [1.1.4](https://github.com/conformia-bndes/conformia-platform/compare/v1.1.3...v1.1.4) (2026-12-07)


### Corrigido

* **a11y:** respeita prefers-reduced-motion e remove foco visivel do landmark main ([7e1d24c](https://github.com/conformia-bndes/conformia-platform/commit/7e1d24c320508bb2cfb6a5bc96e61a037002cc85))
* **ai:** ancoragem ignora o separador de pagina inserido pela extracao ([4041a85](https://github.com/conformia-bndes/conformia-platform/commit/4041a85b7b4c9cb0af11654826fb8ee708df82ba))
* **api:** log de falha da consulta governamental nao ecoa a entrada ([4013b34](https://github.com/conformia-bndes/conformia-platform/commit/4013b341e338b2ac2fc6d1ae1f2287f157173940))
* **api:** mensagens de falha distinguem timeout, conexao, 5xx e nao autorizado ([ce5feea](https://github.com/conformia-bndes/conformia-platform/commit/ce5feea79ff543c28d0262e5235380946454a8a2))
* **compliance:** verificacao manual em tres fases sem transacao no LLM ([d9b8895](https://github.com/conformia-bndes/conformia-platform/commit/d9b8895ca10b4eedfa5a551dc067e4fd331e5608))
* **demo:** cadeia MAKER-&gt;CHECKER so conta como real com sucesso nos dois estagios ([ce16727](https://github.com/conformia-bndes/conformia-platform/commit/ce16727ee6d085fdd5c27e40c0659217e82f139a))
* **documents:** listagem nao falha quando o status muda entre as consultas ([87289b7](https://github.com/conformia-bndes/conformia-platform/commit/87289b7716c26875b7352e5c7cc3339e0b873466))
* **fuzz:** alinha invariante de ancoragem ao separador e ao tamanho minimo ([6c107e3](https://github.com/conformia-bndes/conformia-platform/commit/6c107e33173b9eedec08501f558018eff2839765))
* **fuzz:** exclui de ancoragem as fatias que comecam ou terminam com marca combinante ([de0adac](https://github.com/conformia-bndes/conformia-platform/commit/de0adacdfcec063625698e919e9cc186d53279be))
* **harness-ui:** rotula tentativas HTTP separadamente da tentativa do processamento ([f291328](https://github.com/conformia-bndes/conformia-platform/commit/f291328f81ce9d6b5debee8fd95193b30eab30ee))
* **harness:** separa tentativas HTTP do LLM da tentativa do processamento ([8000746](https://github.com/conformia-bndes/conformia-platform/commit/8000746b01b4a1a9918ccda0f18f78d44a1ef626))
* **infra:** fecha bindings publicos, pina imagens e remove socket do Docker no scan ([0e4fdb0](https://github.com/conformia-bndes/conformia-platform/commit/0e4fdb03384e288ffa3a59ffa35cf29da1a0df95))
* **infra:** isola o projeto da demo e impede apagar volumes no make clean ([1518df1](https://github.com/conformia-bndes/conformia-platform/commit/1518df132c94ad2e1ea330245bdd9de498fa7b84))
* **llm:** envia reasoning_effort opcional ao endpoint compativel ([563ded6](https://github.com/conformia-bndes/conformia-platform/commit/563ded648d5bdce4e82c4713bba1fb19b3ff9ce4))
* **llm:** limita cada chamada LLM a um orcamento total ([2211e9f](https://github.com/conformia-bndes/conformia-platform/commit/2211e9fc8440317b5721a2d2451c590cdaa92e87))
* **llm:** prazo total real por chamada e orcamento global por documento ([ca95c4d](https://github.com/conformia-bndes/conformia-platform/commit/ca95c4d6e8adf12f44861c4c58c9524b25302191))
* **maker-checker:** endurece Maker/Checker, regras e recuperacao do processamento ([5da3fef](https://github.com/conformia-bndes/conformia-platform/commit/5da3fef765edc9a58f97d1a1ca7e225f2bf9cc1b))
* **readiness:** restringe probe LLM a admin com cooldown e prazo total ([26b3044](https://github.com/conformia-bndes/conformia-platform/commit/26b304426c07be490bcecba92497cdd1b7b893a4))
* **security:** endurece autenticacao, uploads, configuracao e autorizacao ([1ac5acd](https://github.com/conformia-bndes/conformia-platform/commit/1ac5acdc8a50c6e03d8a150d0cb328c959467e54))
* **style:** corrige contraste da aba ativa e dos badges de filtro ([3fdcf30](https://github.com/conformia-bndes/conformia-platform/commit/3fdcf301f8751e9fff1e47baf77f01d5e7d2fa02))
* **test:** importa Page do Playwright no E2E da timeline ([51ab71a](https://github.com/conformia-bndes/conformia-platform/commit/51ab71a36d73371e01038900530b5b05a5082d8b))
* **ui:** alvos de toque de 44 px e texto minimo de 12 px nas telas de revisao e laudo ([e1075e0](https://github.com/conformia-bndes/conformia-platform/commit/e1075e037878dd6c60881943f4a22fcd5d161777))
* **ui:** alvos de toque de 44 px no mobile (390 px) ([ad98cc7](https://github.com/conformia-bndes/conformia-platform/commit/ad98cc739d294d242b40dd8df4292c0d08461977))
* **ui:** anima indicador de aba e respeita reduced-motion ([db6b3c0](https://github.com/conformia-bndes/conformia-platform/commit/db6b3c07dfa43b3cd7213b97a13bd66546e2d979))
* **ui:** aviso flutuante fora do cabecalho e uma unica acao Informar Chave ([10a8984](https://github.com/conformia-bndes/conformia-platform/commit/10a898465c55d572b55752422b03e086da7bc12f))
* **worker:** falha por soft time limit sem retry ([910bc50](https://github.com/conformia-bndes/conformia-platform/commit/910bc503f1fb98b9c424400c87b4d55b6672ef0e))
* **worker:** watchdog encerra PROCESSING sem atividade e tarefa em fases ([b7410d1](https://github.com/conformia-bndes/conformia-platform/commit/b7410d13c5bf844269afadb3a534a50663d90b6e))


### Refatoracao

* **harness:** adiciona consulta somente leitura das execucoes do documento ([d61d49d](https://github.com/conformia-bndes/conformia-platform/commit/d61d49dfc34a717daa4f66d8cf7025690b382324))
* **harness:** adiciona contrato, estado incremental e mapeadores puros ([68ebf37](https://github.com/conformia-bndes/conformia-platform/commit/68ebf37603eedd3d5910ed406f065bf2bbd13116))
* **harness:** adiciona timeline de execucao com recuperacao por polling ([0016dcd](https://github.com/conformia-bndes/conformia-platform/commit/0016dcdbd638445a184b309686712202725767b5))
* **harness:** exibe painel Maker-Checker por regra no laudo ([195a639](https://github.com/conformia-bndes/conformia-platform/commit/195a639318323c58bcb239d36dbfab8435e9cccb))
* **harness:** integra painel de execucao na aba de documentos ([5412a35](https://github.com/conformia-bndes/conformia-platform/commit/5412a354895160b2a7e81e62b4bed5cdb9e7a378))
* **harness:** oculta texto livre do Maker no laudo ([8ebb615](https://github.com/conformia-bndes/conformia-platform/commit/8ebb6156b9f2bffe65ddbfa9039f907e45adf4b5))
* **harness:** registra etapas do pipeline nas execucoes observaveis ([de5acac](https://github.com/conformia-bndes/conformia-platform/commit/de5acac44b0fd1ae9ede248e5a3394e0d4753895))
* **harness:** remove texto livre do modelo das saidas persistidas ([e278902](https://github.com/conformia-bndes/conformia-platform/commit/e278902836de50f77078172ccbd2f970a799eded))
* **maker-checker:** persiste citacao do Maker somente quando ancorada ([681ae2d](https://github.com/conformia-bndes/conformia-platform/commit/681ae2d980b603b449a5f973f3509787a487897f))
* **maker-checker:** remove pedido de texto livre dos prompts ([d25ab8e](https://github.com/conformia-bndes/conformia-platform/commit/d25ab8e772559f311713328ca82ad57bc5f026c1))
* **processing:** transacoes curtas com tentativa vigente ([fd25bdf](https://github.com/conformia-bndes/conformia-platform/commit/fd25bdf46e3d67919dbf06a4af2ec4106176f8c8))
* **processing:** transacoes curtas com tentativa vigente ([1339a89](https://github.com/conformia-bndes/conformia-platform/commit/1339a89f68d685fbc35cb5f0c09a656243d551c0))
* **ui:** componentes padronizados de estado e botao; erro nao vira estado vazio ([befc0bf](https://github.com/conformia-bndes/conformia-platform/commit/befc0bf526d1481c4bfdd972754c782e827f8869))
* **ui:** padroniza tabelas, campos e modal ([f23148d](https://github.com/conformia-bndes/conformia-platform/commit/f23148d1fd931b500496e6134f033d2494550c9c))


### Documentacao

* **demo:** adiciona runbook e notas de isolamento da demonstracao ([e709312](https://github.com/conformia-bndes/conformia-platform/commit/e709312e17ab903727b159434bdf191c69447aa2))
* **demo:** atualiza dossie de readiness com veredito, ensaios e evidencias sanitizadas ([a355e28](https://github.com/conformia-bndes/conformia-platform/commit/a355e2874467a4688bf5527ed254bb6ef53d6cb4))
* **demo:** registra ensaio 4 com provedor em HTTP 429 ([472b234](https://github.com/conformia-bndes/conformia-platform/commit/472b234197e0a35859fec4fc701a84be966a03bc))
* **demo:** registra ensaio 5 com provedor em HTTP 429 ([f90a6a2](https://github.com/conformia-bndes/conformia-platform/commit/f90a6a289a3cb149b8c4ed2b09d1ccb236f3ca5d))
* **demo:** registra ensaio 6 com modelo local no Ollama ([b06f2f3](https://github.com/conformia-bndes/conformia-platform/commit/b06f2f3b049ed001af38decd8bbe1d01495f9fee))
* **demo:** registra ensaio 7 com qwen3.5:4b no Ollama ([808fdf2](https://github.com/conformia-bndes/conformia-platform/commit/808fdf2882d764e06fbf6bcaef874d97fde7890c))
* **demo:** registra ensaio rehearsal-8 com qwen3.5 local ([9fe4df1](https://github.com/conformia-bndes/conformia-platform/commit/9fe4df18262a0648867a84f4c9babcf672d1d3a1))
* **demo:** registra fechamento de L-04, L-05 e L-14 ([f351ffd](https://github.com/conformia-bndes/conformia-platform/commit/f351ffdfeda82cae2f233aaa7de04cf1140928bc))
* **harness:** documenta contrato, estagios, codigos e limites do harness ([dfb3505](https://github.com/conformia-bndes/conformia-platform/commit/dfb35059d4153343a3903ce4c03870c45a5a7460))
* **llm:** orcamento de tempo da avaliacao e fail-closed por orcamento ([5fd1b9f](https://github.com/conformia-bndes/conformia-platform/commit/5fd1b9f7205d5244ede65afb8fb79df87b0e650c))
* **runbook:** documenta regras do probe LLM e variacao do veredito ([85bff73](https://github.com/conformia-bndes/conformia-platform/commit/85bff73a1cea0f025453508407980f183a0651e6))

## [1.1.3](https://github.com/conformia-bndes/conformia-platform/compare/v1.1.2...v1.1.3) (2026-12-02)


### Corrigido

* **rf13:** identifique o ambiente da RFB e documente os aceites ([f9b311b](https://github.com/conformia-bndes/conformia-platform/commit/f9b311ba927abef0c32b1c1b54888ccbeb05e72d))

## [1.1.2](https://github.com/conformia-bndes/conformia-platform/compare/v1.1.1...v1.1.2) (2026-12-02)


### Corrigido

* **crf:** interprete a faixa de vigência e a certificação ([6422e0a](https://github.com/conformia-bndes/conformia-platform/commit/6422e0a6e8a169a7f6b4250b733830ee11fa9110))

## [1.1.1](https://github.com/conformia-bndes/conformia-platform/compare/v1.1.0...v1.1.1) (2026-12-02)


### Documentacao

* **demo:** publique a demonstração no Firebase Spark ([2634be8](https://github.com/conformia-bndes/conformia-platform/commit/2634be83ad8d5ce6fd7f5370fe0e08cc252b8436))

## [1.1.0](https://github.com/conformia-bndes/conformia-platform/compare/v1.0.0...v1.1.0) (2026-12-02)


### Adicionado

* **alertas:** vincular certidoes a carteira e entregar avisos SMTP ([1fd4e8e](https://github.com/conformia-bndes/conformia-platform/commit/1fd4e8e3895448bfdca4c4f35a89698305b9299e))
* **analytics:** mostre indicadores medidos de qualidade ([0f6399f](https://github.com/conformia-bndes/conformia-platform/commit/0f6399ffd5f201caf65732e6200361b9819a18b1))
* **analytics:** mostre indicadores medidos de qualidade ([9faeee4](https://github.com/conformia-bndes/conformia-platform/commit/9faeee4c3f8cf41302f027bc4e36c35b27b4aca1))
* **api:** alertas de vencimento de certidoes (RF14) ([18aac43](https://github.com/conformia-bndes/conformia-platform/commit/18aac43cc920f4bf6b610abffe744b8a22a4ef12))
* **api:** listar certidoes proximas do vencimento e emitir avisos provisorios (RF14) ([67ac55b](https://github.com/conformia-bndes/conformia-platform/commit/67ac55b38e8555a5366e1eefcd7afe3e3650880b))
* **backend:** endpoint de leitura inline do PDF original no MinIO ([b03f94d](https://github.com/conformia-bndes/conformia-platform/commit/b03f94d013de78f55697e05976908f883d19bc13))
* **config:** adicionar EXPIRY_ALERT_DAYS para alertas de vencimento ([3258361](https://github.com/conformia-bndes/conformia-platform/commit/3258361b96c4bb6a50ad870ef5e6621ee21eeb18))
* **connectors:** integre contratos oficiais de RFB e CGU ([2b7c426](https://github.com/conformia-bndes/conformia-platform/commit/2b7c426dbfce5d712db02f33adffc0e0d8644725))
* **connectors:** integre contratos oficiais de RFB e CGU ([b7c34e9](https://github.com/conformia-bndes/conformia-platform/commit/b7c34e9d1af681cbcc6e2529bf37df0d956fd385))
* **frontend:** anime transições e respeite o movimento reduzido ([df48458](https://github.com/conformia-bndes/conformia-platform/commit/df484582ea3a18f2d5ce542fa7ec8b01d21c9dbb))
* **frontend:** autenticacao no upload, paginacao e ordenacao da lista ([210dcd0](https://github.com/conformia-bndes/conformia-platform/commit/210dcd0279efb7896edc794c1d43ef2bf76d47c0))
* **frontend:** exportacao do laudo oficial em PDF com layout A4 de auditoria ([183a9d4](https://github.com/conformia-bndes/conformia-platform/commit/183a9d4465a4b17f02b4eeaa668ba5497072886a))
* **frontend:** melhore navegação e carregue módulos sob demanda ([5423d94](https://github.com/conformia-bndes/conformia-platform/commit/5423d94cf99552b30a84fd5f7899d87255b0cf3d))
* **frontend:** navegacao sequencial anterior e proximo na fila de revisao ([f1da689](https://github.com/conformia-bndes/conformia-platform/commit/f1da689a50db0037a8a4ab858fec45e894a54c84))
* **frontend:** pagina dedicada para resultado da avaliacao com retorno a lista ([32d16e6](https://github.com/conformia-bndes/conformia-platform/commit/32d16e66fd3530ad81c9de5345eefad3819aed84))
* **frontend:** polling de revisao humana e filtros na lista de documentos ([1cc0fcb](https://github.com/conformia-bndes/conformia-platform/commit/1cc0fcb5d8d73b2b0361ed50942f47b345799ba3))
* **frontend:** visualizador de PDF lado a lado com salto de pagina e status no cabecalho ([7b3da96](https://github.com/conformia-bndes/conformia-platform/commit/7b3da96bdf35026e772d7ca950653ceb8dbe30dd))
* **frontend:** visualizador PDF.js protegido com destaque de citacoes e modo modal ([610d939](https://github.com/conformia-bndes/conformia-platform/commit/610d9398f81926d07b34536a7bcf34e5113d5c1b))
* **portfolio:** agende revalidações diárias com Celery Beat ([00244ba](https://github.com/conformia-bndes/conformia-platform/commit/00244ba4b8dacf66a99660f1609cc371e7410bc9))
* **portfolio:** agende revalidações diárias com Celery Beat ([3d42941](https://github.com/conformia-bndes/conformia-platform/commit/3d429412563b3be74e3fdbf760a4b1759a66336c))
* **portfolio:** disponibilize alertas e carteira na navegação ([7140763](https://github.com/conformia-bndes/conformia-platform/commit/7140763a53f61d56b50f074f5455ab164d31781e))
* **release:** promova a entrega pós-MVP verificada ([56f91c4](https://github.com/conformia-bndes/conformia-platform/commit/56f91c4f08571c4228b9060411243f243bf31215))
* **report:** exporte o laudo técnico em PDF ([0429411](https://github.com/conformia-bndes/conformia-platform/commit/0429411db0dd5c2d6a0e3b627c9626dcbdaae167))
* **report:** exporte o laudo técnico em PDF ([2bbee26](https://github.com/conformia-bndes/conformia-platform/commit/2bbee267fa2bac4b121b6941970504123abe7ee7))
* **review:** complete a fila de revisão e a exibição do PDF original ([2e1616c](https://github.com/conformia-bndes/conformia-platform/commit/2e1616c629b54714f262c01b67678959b29afefa))


### Corrigido

* **analytics:** alinhe erros de período ao OpenAPI ([4c55686](https://github.com/conformia-bndes/conformia-platform/commit/4c5568681fcc22b5dfcd00da51d2d5443b4cac8a))
* **connectors:** declare erros de negócio no OpenAPI ([9b5d108](https://github.com/conformia-bndes/conformia-platform/commit/9b5d1082ececdb43ba6874d925a2324bf8755f76))
* **deploy:** sirva SPA e API na mesma origem ([8eb9cd9](https://github.com/conformia-bndes/conformia-platform/commit/8eb9cd9d05bdbc97e8e85612460baed01c8edfcb))
* **deploy:** sirva SPA e API na mesma origem ([15a49a3](https://github.com/conformia-bndes/conformia-platform/commit/15a49a3d90302fc715a08a92cd84d6c1db7d9c28))
* **deps:** atualize dependências transitivas do frontend ([13c525d](https://github.com/conformia-bndes/conformia-platform/commit/13c525dbe4a1001e4c613ee058356c929dbf1bfe))
* **frontend:** atualizar cross-spawn para corrigir vulnerabilidade critica no npm audit ([7565573](https://github.com/conformia-bndes/conformia-platform/commit/7565573a0f43dc8a49070faf7e01163f94f85e63))
* **frontend:** exibir laudo salvo via GET results quando verify retorna 409 ([026444e](https://github.com/conformia-bndes/conformia-platform/commit/026444e8c0ccb378c52f97d29b299e41ed815e0b))
* **frontend:** toast flutuante animado no topo e protecao de verificacao ([70df77a](https://github.com/conformia-bndes/conformia-platform/commit/70df77a1654b23afa3d993b94f86951b22e1540c))
* **pdf:** torne a página navegável por teclado e leitor de tela ([0ef678a](https://github.com/conformia-bndes/conformia-platform/commit/0ef678ae15b1d93e69a19efe0a0ebc5c7885bd47))
* **release:** corrija a segurança e finalize a interface ([1c105fc](https://github.com/conformia-bndes/conformia-platform/commit/1c105fc60af7c5f5e0a5da73899c74bb7c69db4b))
* **review:** filtre e pagine toda a fila documental ([dfb54f6](https://github.com/conformia-bndes/conformia-platform/commit/dfb54f6d913bb77102bdf1044dc45e32a25b2445))
* **review:** mantenha o foco no visualizador PDF modal ([e1cc4b7](https://github.com/conformia-bndes/conformia-platform/commit/e1cc4b77db939f57e7b73fc6db1eb1fcc7d836c1))
* **review:** mantenha o foco no visualizador PDF modal ([c61814b](https://github.com/conformia-bndes/conformia-platform/commit/c61814b0b6cb51fa733abc35fd94d163296dcdf2))
* **security:** proteja segmentos de rota e registros de PDF ([25d836a](https://github.com/conformia-bndes/conformia-platform/commit/25d836a50662cb83b883a3e942c0dfb97c06916b))


### Desempenho

* **frontend:** pré-comprima os arquivos estáticos ([76b5ec6](https://github.com/conformia-bndes/conformia-platform/commit/76b5ec63dc0c34fae0b8cc3279a2d6ea72430922))


### Refatoracao

* **rules:** extrair rule_requires_validity como criterio unico de validade ([26dcb32](https://github.com/conformia-bndes/conformia-platform/commit/26dcb323778260b9db3008e4b3f3f4d29f3cd36b))


### Documentacao

* alinhe guia rápido e referência à API atual ([735408e](https://github.com/conformia-bndes/conformia-platform/commit/735408e52ad9850d6c648744c4cd003f391f3e74))
* alinhe guia rápido e referência à API atual ([3035549](https://github.com/conformia-bndes/conformia-platform/commit/3035549574daee43674349ed23df172e5e530c3a))
* **delivery:** registre aceites e verificação da release ([2755dab](https://github.com/conformia-bndes/conformia-platform/commit/2755dabb30a22a90b9ce5b44a7b245555dddf7f3))
* **delivery:** registre aceites e verificação da release ([3d3a64a](https://github.com/conformia-bndes/conformia-platform/commit/3d3a64af0fe5dadec8054ff1557ff3486f446325))
* **samples:** adicionar CND Federal realista de 2 paginas ([b30c1a9](https://github.com/conformia-bndes/conformia-platform/commit/b30c1a92d574e4e8f681813a4520ba01ff7023fb))

## [1.0.0](https://github.com/conformia-bndes/conformia-platform/compare/v1.0.0-rc.1...v1.0.0) (2026-11-29)


### Corrigido

* **api,worker:** completar limpeza local e sanitizacao de erros no worker ([#169](https://github.com/conformia-bndes/conformia-platform/issues/169)) ([b9375d0](https://github.com/conformia-bndes/conformia-platform/commit/b9375d059826eb6c16839776687c6df8adaeda5c))
* **api,worker:** endurecer upload, worker e OCR (AUD-15) ([#169](https://github.com/conformia-bndes/conformia-platform/issues/169)) ([76439d1](https://github.com/conformia-bndes/conformia-platform/commit/76439d1597ecadbec120024248a3d00cf96e45e7))
* **api:** endurecer upload (modo sincrono, limite de paginas, copia local e erros) ([3193078](https://github.com/conformia-bndes/conformia-platform/commit/3193078b9c4b82c0724204b3e12b8faf0194cc2e))
* **backend:** alinhar teste de auditoria do worker ao UPLOAD_DIR validado ([#164](https://github.com/conformia-bndes/conformia-platform/issues/164)) ([af21da7](https://github.com/conformia-bndes/conformia-platform/commit/af21da7327fada3dd1879cf52e25bcea29534bf7))
* **idp:** limitar paginas e usar mensagens publicas no extrator ([76b2a77](https://github.com/conformia-bndes/conformia-platform/commit/76b2a7750fd4e5a14e26205a512678882efc4e3c))
* **infra:** usar !override no compose de producao para expor frontend e rules ([#164](https://github.com/conformia-bndes/conformia-platform/issues/164)) ([73176e4](https://github.com/conformia-bndes/conformia-platform/commit/73176e405b437eadac34db069e73b87d11d460e8))
* **infra:** usar !override no compose de producao para expor frontend e rules ([#164](https://github.com/conformia-bndes/conformia-platform/issues/164)) ([f0b8956](https://github.com/conformia-bndes/conformia-platform/commit/f0b895683a6fa0762a9c20e9d014be6d9b35b1b2))
* **reviews,compliance:** bloqueia reavaliacao HTTP 409 durante revisao pendente ou finalizada ([#199](https://github.com/conformia-bndes/conformia-platform/issues/199)) ([279a6fa](https://github.com/conformia-bndes/conformia-platform/commit/279a6fa8bab703c5158f2d42fc5ac081dc95371c))
* **reviews,compliance:** bloqueia reavaliacao HTTP 409 durante revisao pendente ou finalizada ([#199](https://github.com/conformia-bndes/conformia-platform/issues/199)) ([10fa6b9](https://github.com/conformia-bndes/conformia-platform/commit/10fa6b9a1edc30bc5b4025e86d784f1524a42610))
* **rules,frontend:** exibir trecho literal e pagina por regra no laudo ([#55](https://github.com/conformia-bndes/conformia-platform/issues/55)) ([e8f4d75](https://github.com/conformia-bndes/conformia-platform/commit/e8f4d75fbccbe83bc30f3a6ca045ec6b0b3834da))
* **rules,frontend:** exibir trecho literal e pagina por regra no laudo ([#55](https://github.com/conformia-bndes/conformia-platform/issues/55)) ([0b28ab1](https://github.com/conformia-bndes/conformia-platform/commit/0b28ab1183784090291022ee7db246a1f625ae90))
* **rules:** unificar validade multipla, ampliar termos impeditivos e validar regex_patterns ([54242e6](https://github.com/conformia-bndes/conformia-platform/commit/54242e67882d9d87a680507df00d662239c90401))
* **rules:** unificar validade multipla, ampliar termos impeditivos e validar regex_patterns ([1319d30](https://github.com/conformia-bndes/conformia-platform/commit/1319d30b047f870b9d888580604c70a9d7893184)), closes [#162](https://github.com/conformia-bndes/conformia-platform/issues/162)
* **test:** permitir avanco de versao pos-rc1 no release-please ([561d461](https://github.com/conformia-bndes/conformia-platform/commit/561d46137c121b92852a41640056613a4bb04ff7))
* **test:** permitir avanco de versao pos-rc1 no release-please ([5b917d9](https://github.com/conformia-bndes/conformia-platform/commit/5b917d9f4b4c1e745513d0421457eddc4fd1cad8))
* **worker:** confirmacao tardia, retry seletivo, guard de status e timeout ([#173](https://github.com/conformia-bndes/conformia-platform/issues/173)) ([0f9b142](https://github.com/conformia-bndes/conformia-platform/commit/0f9b142c796b346a2ceec6dd2093fe34bbb016d3))
* **worker:** confirmacao tardia, retry seletivo, guard de status e timeout ([#173](https://github.com/conformia-bndes/conformia-platform/issues/173)) ([85c944f](https://github.com/conformia-bndes/conformia-platform/commit/85c944f460ab97a9630da77058f3d0fabc19d5ad))


### Seguranca

* **ai:** delimitar documento nao confiavel, fatiar truncamento e reforcar grounding ([#165](https://github.com/conformia-bndes/conformia-platform/issues/165)) ([73e0243](https://github.com/conformia-bndes/conformia-platform/commit/73e0243c0dc4f5834f8299de5425ab026af9725f))
* **auth,audit:** impor RBAC por rota, executor real na auditoria e ADR-005 ([0d16838](https://github.com/conformia-bndes/conformia-platform/commit/0d16838d0ae89e1ff691deb398845927f5d4446b)), closes [#163](https://github.com/conformia-bndes/conformia-platform/issues/163)
* **db:** impor triggers append-only e CHECK constraints na migration 003 (RNF03) ([11fa416](https://github.com/conformia-bndes/conformia-platform/commit/11fa416587b8b6b7b799f683b1446b0536493ee3)), closes [#167](https://github.com/conformia-bndes/conformia-platform/issues/167)


### Documentacao

* **demo:** atualizar roteiro executavel, plano B de API e validacao de amostras ficticias ([b464167](https://github.com/conformia-bndes/conformia-platform/commit/b464167f38610a3d77cf973f97ee4e628fc25ca8)), closes [#63](https://github.com/conformia-bndes/conformia-platform/issues/63)
* **demo:** registra evidencias do ensaio ao vivo com Docker e OCR ([#63](https://github.com/conformia-bndes/conformia-platform/issues/63)) ([f4a788d](https://github.com/conformia-bndes/conformia-platform/commit/f4a788dc845476f19a9a2e872eca459b79c2dce6))
* **demo:** restaurar itens manuais pendentes do ensaio com apresentadores ([#63](https://github.com/conformia-bndes/conformia-platform/issues/63)) ([b5369a7](https://github.com/conformia-bndes/conformia-platform/commit/b5369a7dbcf17ce078ecbae6a10d7a0b342e1b21))
* **demo:** restaurar itens manuais pendentes do ensaio com apresentadores ([#63](https://github.com/conformia-bndes/conformia-platform/issues/63)) ([f4a2576](https://github.com/conformia-bndes/conformia-platform/commit/f4a2576078ddaa49541a9e2921b010c591ea5123))
* **demo:** roteiro cronometrado de 5 atos, plano B de OCR e suite de ensaio ([#63](https://github.com/conformia-bndes/conformia-platform/issues/63)) ([1b46587](https://github.com/conformia-bndes/conformia-platform/commit/1b4658778e42e6fa5c07adc81ee6fd1857b6d256))
* **frontend:** documentar identidade visual institucional BNDES com amostras ([035c255](https://github.com/conformia-bndes/conformia-platform/commit/035c255c9944944f2b4e8cc4ffaebfcf25612138))
* **frontend:** documentar identidade visual institucional BNDES com amostras ([292d33a](https://github.com/conformia-bndes/conformia-platform/commit/292d33a0ce4a9b15934a29b169c723bfa31d0c9b))
* **governance:** registrar bypass_mode pull_request aplicado e corte v1.0.0 ([#171](https://github.com/conformia-bndes/conformia-platform/issues/171)) ([a7d35b0](https://github.com/conformia-bndes/conformia-platform/commit/a7d35b0de2359c700ff71a3e5e94ae44dce8b925))
* **governance:** registrar bypass_mode pull_request aplicado e corte v1.0.0 ([#171](https://github.com/conformia-bndes/conformia-platform/issues/171)) ([02bf752](https://github.com/conformia-bndes/conformia-platform/commit/02bf7521291ad34b8a78697d3b55e5d5b35b2468))
* **main:** sincronizar governance e preparar corte v1.0.0 ([387d250](https://github.com/conformia-bndes/conformia-platform/commit/387d250a2b1e949ebdadc58ba0fd0183c1d368ad))
* **planning:** consolidar evidencias finais, SHA candidato e ata Go/No-Go ([#168](https://github.com/conformia-bndes/conformia-platform/issues/168), [#64](https://github.com/conformia-bndes/conformia-platform/issues/64)) ([fce1767](https://github.com/conformia-bndes/conformia-platform/commit/fce17679f308291ccc52b67e3b26ee2bd59da340))
* **planning:** consolidar evidencias finais, SHA candidato e ata Go/No-Go ([#168](https://github.com/conformia-bndes/conformia-platform/issues/168), [#64](https://github.com/conformia-bndes/conformia-platform/issues/64)) ([8ee4ae0](https://github.com/conformia-bndes/conformia-platform/commit/8ee4ae07ee745059c12f7723cd24ce98f5de8f0b))

## [1.0.0-rc.1](https://github.com/conformia-bndes/conformia-platform/compare/v0.4.1...v1.0.0-rc.1) (2026-11-27)


### Adicionado

* **frontend:** adicionar backoff, limite e pausa por visibilidade no polling ([#175](https://github.com/conformia-bndes/conformia-platform/issues/175)) ([ba7fc18](https://github.com/conformia-bndes/conformia-platform/commit/ba7fc18937e3537b041bb668180bba1f29ebb375))
* **frontend:** aplicar identidade visual institucional BNDES ([a59a9c2](https://github.com/conformia-bndes/conformia-platform/commit/a59a9c238f4121f966e63cd776142e50a29ab869))
* **frontend:** confianca da extracao e valores nao textuais nas evidencias por pagina ([5e70e7e](https://github.com/conformia-bndes/conformia-platform/commit/5e70e7e17dc3b463f9c0c8a9813177d917662712))
* **frontend:** confianca da extracao e valores nao textuais nas evidencias por pagina ([d8a33f1](https://github.com/conformia-bndes/conformia-platform/commit/d8a33f1aa385510955bb6fed99aa9ae058719206))
* **frontend:** drag-and-drop, dropdowns no laudo e menu mobile responsivo ([3e000e5](https://github.com/conformia-bndes/conformia-platform/commit/3e000e55b2bd50a5057e6be851b0e0626917bc5a))
* **frontend:** identidade visual BNDES, acessibilidade, UX responsiva e traducao PT-BR ([632aa18](https://github.com/conformia-bndes/conformia-platform/commit/632aa18977b53688fefdca504df27c630b294c6c))
* **frontend:** melhorar acessibilidade WAI-ARIA, foco e atalhos de teclado ([9f751d5](https://github.com/conformia-bndes/conformia-platform/commit/9f751d5b53730658107937b3b71350631031f6be))
* **frontend:** polling backoff 175 ([af23387](https://github.com/conformia-bndes/conformia-platform/commit/af23387eba45809b5659f6ce89283d2602bb7d1d))
* **frontend:** validar upload e formato da chave e formatar evidencias ([2c0eaf4](https://github.com/conformia-bndes/conformia-platform/commit/2c0eaf40b86535536247d339ebaf6cf686a27967))
* **idp:** detectar licenca ambiental e CEIS/CNEP no parser ([8bb2283](https://github.com/conformia-bndes/conformia-platform/commit/8bb22834914bef7ec12803e1d1e85ae9c96a6c03))


### Corrigido

* **backend:** total upload deadline for MinIO and Redis calls ([9bfad81](https://github.com/conformia-bndes/conformia-platform/commit/9bfad817f255eddd265cee3d9911196ca86785c6))
* **frontend:** avisar falhas consecutivas apos esgotar o polling ([ab9972c](https://github.com/conformia-bndes/conformia-platform/commit/ab9972c86c61f15d3d277efb1adf5b5c476c6857))
* **frontend:** foco estavel no modal da chave e tom seguro na revisao final ([81f72f8](https://github.com/conformia-bndes/conformia-platform/commit/81f72f8c5e7f0fa8824dde2f2f124a09bd3752e7))
* **frontend:** traduzir rotulos para PT-BR e corrigir cores semanticas de status ([a1ab3c9](https://github.com/conformia-bndes/conformia-platform/commit/a1ab3c9ae89214f8f44d468da9c57a7133e4c9d5))
* **rules:** revisao manual para sancao descrita sem termo exato na RULE-006 ([c4dba07](https://github.com/conformia-bndes/conformia-platform/commit/c4dba073decdc40d8c3c152ae2c1fe5eacde6871))


### Documentacao

* alinhar RULE-BNDES-006 ao [#143](https://github.com/conformia-bndes/conformia-platform/issues/143) e registrar lacuna da multa ([8e9211e](https://github.com/conformia-bndes/conformia-platform/commit/8e9211e48337917905d122a226e7ed4d4f4ddb10))
* **planning:** atualizar branch, datas e status para 13/11 ([abc4a22](https://github.com/conformia-bndes/conformia-platform/commit/abc4a22adfdf9f020f243e26efe64f52fb3dcffe))
* **planning:** atualizar documentos com a auditoria de 23/11 ([36c5d4a](https://github.com/conformia-bndes/conformia-platform/commit/36c5d4a283e07ac0d01b1646687010565e4affc1)), closes [#130](https://github.com/conformia-bndes/conformia-platform/issues/130)
* **planning:** marcar datas antigas de entrega como historicas ([9d7bd34](https://github.com/conformia-bndes/conformia-platform/commit/9d7bd346946c377097607b0127bae5757d81ee5a))
* **planning:** vincular itens T-ID concluidos a issues e PRs de origem ([740b395](https://github.com/conformia-bndes/conformia-platform/commit/740b3957fa61983e3aa7e6258838ae96758eb34d))
* **planning:** vincular itens T-ID concluidos a issues e PRs de origem ([72206c8](https://github.com/conformia-bndes/conformia-platform/commit/72206c89b1350ee07ad6a16197bdaabc7c598643)), closes [#131](https://github.com/conformia-bndes/conformia-platform/issues/131)
* **samples:** adicionar dossie digitalizado multipagina para testes de OCR lento ([87d5f37](https://github.com/conformia-bndes/conformia-platform/commit/87d5f37da9840fcd0b62162c51cd385bb81762f1))

## [0.4.1](https://github.com/conformia-bndes/conformia-platform/compare/v0.4.0...v0.4.1) (2026-11-22)


### Corrigido

* **cd:** injetar envs obrigatorias de Settings na validacao runtime do backend ([f8ff591](https://github.com/conformia-bndes/conformia-platform/commit/f8ff5918fe7a860746db81a41659898b03a25a3c))
* **cd:** injetar envs obrigatorias na validacao runtime do backend ([98a57c5](https://github.com/conformia-bndes/conformia-platform/commit/98a57c5e463dab33f8bf0eb95184121b42ce8d59))
* **cd:** promover correcao da validacao runtime do backend em main ([764df36](https://github.com/conformia-bndes/conformia-platform/commit/764df3637ec4b193ca9e4c332c35e444891fa97f))

## [0.4.0](https://github.com/conformia-bndes/conformia-platform/compare/v0.3.0...v0.4.0) (2026-11-22)


### Adicionado

* **ai:** JSON mode, retentativas e timeout configuravel para provedores de LLM ([cb8e911](https://github.com/conformia-bndes/conformia-platform/commit/cb8e911296ae263b9139390ddaeeb060679d66b0)), closes [#129](https://github.com/conformia-bndes/conformia-platform/issues/129)
* **ai:** provedor de LLM configuravel (OpenRouter), JSON mode e retentativas ([a9359a9](https://github.com/conformia-bndes/conformia-platform/commit/a9359a9db2ca160c68609bf87d51aceb042bb9f9))
* **ai:** tornar a URL base do LLM configuravel (LLM_BASE_URL) ([0615c1d](https://github.com/conformia-bndes/conformia-platform/commit/0615c1d4d9c35a12e19c012885c928895825e78c)), closes [#129](https://github.com/conformia-bndes/conformia-platform/issues/129)
* **demo,docs:** roteiro de demo, provedor LLM e checklist Go/No-Go ([#63](https://github.com/conformia-bndes/conformia-platform/issues/63), [#64](https://github.com/conformia-bndes/conformia-platform/issues/64), [#129](https://github.com/conformia-bndes/conformia-platform/issues/129)) ([657f459](https://github.com/conformia-bndes/conformia-platform/commit/657f459bf7eb0c04fe0c1b870802bd1a5fcd3b6c))
* **demo,docs:** roteiro de demo, provedor LLM e checklist Go/No-Go ([#63](https://github.com/conformia-bndes/conformia-platform/issues/63), [#64](https://github.com/conformia-bndes/conformia-platform/issues/64), [#129](https://github.com/conformia-bndes/conformia-platform/issues/129)) ([79cd973](https://github.com/conformia-bndes/conformia-platform/commit/79cd973c8fe610c1c4848d45d47ba3f9c98b9b7c))
* **frontend:** adicionar entrada em memoria de X-API-Key na sessao (T06c) ([c406237](https://github.com/conformia-bndes/conformia-platform/commit/c4062372ce1c8d59acaed9dc47e66f7e4fd56ad3))
* **frontend:** adicionar polling de processamento, estados vazios e badges de status ([fa01bee](https://github.com/conformia-bndes/conformia-platform/commit/fa01beee4aeb909e7188707f5d126777e18869d9))
* **frontend:** adicionar revisao humana maker-checker e evidencias por pagina (T06b) ([56ddb28](https://github.com/conformia-bndes/conformia-platform/commit/56ddb2855fe8ea929cee33c5e3c650d1b05eb094))
* **frontend:** componentizacao, X-API-Key em memoria e revisao humana (T06b/T06c) ([535cbd8](https://github.com/conformia-bndes/conformia-platform/commit/535cbd86dc446937a95d70a778b9addba226d0c6))
* **infra:** definir limites de recursos, concorrencia e perfil de pr… ([7148804](https://github.com/conformia-bndes/conformia-platform/commit/714880428def5201dd975431b820a95d79d2f3f3))
* **infra:** definir limites de recursos, concorrencia e perfil de producao ([#103](https://github.com/conformia-bndes/conformia-platform/issues/103)) ([d5362ae](https://github.com/conformia-bndes/conformia-platform/commit/d5362ae08f2094b24eea123b14db6a0e655cee1e))
* **smoke:** validar laudo de conformidade e revisao humana no smoke … ([ef761e0](https://github.com/conformia-bndes/conformia-platform/commit/ef761e09f470d0f8c6e4f7a40ca7902bd32e841a))
* **smoke:** validar laudo de conformidade e revisao humana no smoke ([#57](https://github.com/conformia-bndes/conformia-platform/issues/57)) ([a5080ea](https://github.com/conformia-bndes/conformia-platform/commit/a5080ea44aa67340f82d2ca5a7c194526906ca87))


### Corrigido

* **backend:** upgrade apt packages in runtime image build ([a51cb62](https://github.com/conformia-bndes/conformia-platform/commit/a51cb6294ff8adba61bca18ac66a09479735d910))
* **ci:** declarar e atribuir separadamente os segredos do passo de OCR (SC2155) ([e73cde9](https://github.com/conformia-bndes/conformia-platform/commit/e73cde96025fdbc65ed621232ead3d2eb4a8b7dc)), closes [#128](https://github.com/conformia-bndes/conformia-platform/issues/128)
* **ci:** passar as variaveis obrigatorias ao validar o OCR no container ([e7ac57a](https://github.com/conformia-bndes/conformia-platform/commit/e7ac57a731be657181e4e7b6418403c009175689)), closes [#128](https://github.com/conformia-bndes/conformia-platform/issues/128)
* **env:** falhar com mensagem clara quando o .env esta desatualizado … ([4b306a4](https://github.com/conformia-bndes/conformia-platform/commit/4b306a46ee48ca59d98b6a92a72fb04dffd20c16))
* **env:** falhar com mensagem clara quando o .env esta desatualizado ([#101](https://github.com/conformia-bndes/conformia-platform/issues/101)) ([d77c0fd](https://github.com/conformia-bndes/conformia-platform/commit/d77c0fdaa070374abdfd909c03ab1df231dd5ecb))
* **env:** remover o alias --update nao documentado do setup-env ([6b35b2c](https://github.com/conformia-bndes/conformia-platform/commit/6b35b2cc55f49f791128512e9622727a572aa5f7)), closes [#101](https://github.com/conformia-bndes/conformia-platform/issues/101)
* **infra:** invalidar o cache do apk upgrade da imagem do frontend (Trivy) ([7093d82](https://github.com/conformia-bndes/conformia-platform/commit/7093d823937eaadec37f9614f4c05805da9068fb)), closes [#126](https://github.com/conformia-bndes/conformia-platform/issues/126)
* **infra:** invalidar o cache do apk upgrade da imagem do frontend (Trivy) ([9427831](https://github.com/conformia-bndes/conformia-platform/commit/9427831723fced17fb04b825b57a42e15fa66632)), closes [#126](https://github.com/conformia-bndes/conformia-platform/issues/126)
* **infra:** invalidar o cache do apt/apk upgrade das imagens (Trivy) ([4d7c250](https://github.com/conformia-bndes/conformia-platform/commit/4d7c250cdd50f4f7f5bf0f24d2776e97574cccc2))
* **infra:** invalidar o cache do apt/apk upgrade das imagens (Trivy) ([928e5ad](https://github.com/conformia-bndes/conformia-platform/commit/928e5ad9671fdfbcad810af4733627c0ecfb8723))
* **infra:** invalidar tambem o cache do apt-get install da imagem do backend (Trivy) ([4dc0724](https://github.com/conformia-bndes/conformia-platform/commit/4dc07243ccd6e0679572bfb5a0033020144a54ba)), closes [#126](https://github.com/conformia-bndes/conformia-platform/issues/126)
* **infra:** invalidar tambem o cache do apt-get install da imagem do backend (Trivy) ([80d8634](https://github.com/conformia-bndes/conformia-platform/commit/80d8634fb1aba5a7c9c3a6f1677ab0559270be17)), closes [#126](https://github.com/conformia-bndes/conformia-platform/issues/126)
* **rules:** RULE-BNDES-006 nao aprova mais so com CEIS + nada consta ([7a6dce3](https://github.com/conformia-bndes/conformia-platform/commit/7a6dce3acd02370806559700f906e06eeb05aa32))
* **rules:** RULE-BNDES-006 nao aprova so com CEIS + nada consta ([2e4ab1d](https://github.com/conformia-bndes/conformia-platform/commit/2e4ab1d6052f6e724621eb16ea40788fb66cf09a))
* **smoke:** proteger API_USERS com aspas simples e nao engolir erros no make env ([e431400](https://github.com/conformia-bndes/conformia-platform/commit/e43140013f30b6ca0871f3852108b134d116880a)), closes [#127](https://github.com/conformia-bndes/conformia-platform/issues/127)
* **smoke:** validar .env gerado por --setup-env contra Settings em config.py ([#127](https://github.com/conformia-bndes/conformia-platform/issues/127)) ([95d1f35](https://github.com/conformia-bndes/conformia-platform/commit/95d1f35280e1138481b16683640aab098572a51b))


### Seguranca

* **smoke:** eliminar armazenamento em texto claro de chaves no .env e alinhar assercoes ([#57](https://github.com/conformia-bndes/conformia-platform/issues/57)) ([38109c4](https://github.com/conformia-bndes/conformia-platform/commit/38109c402ebcb2897733e592ef19c5823688c3c1))


### Refatoracao

* **frontend:** extrair componentes de UI do App.tsx ([3817a2c](https://github.com/conformia-bndes/conformia-platform/commit/3817a2ce155dd66364b137772cdf7f5e0683eaad))


### Documentacao

* **evals:** reavalia dataset sintetico apos o PR [#44](https://github.com/conformia-bndes/conformia-platform/issues/44) ([f5f286a](https://github.com/conformia-bndes/conformia-platform/commit/f5f286aeb314a2171d8b9560cb8a201a41f9fe58))
* **governance:** ADR-004 protecao de main e revisao por pares ([7b5243d](https://github.com/conformia-bndes/conformia-platform/commit/7b5243d1fd5e9bdd5bd55abb3d029600439c1680))
* **governance:** ADR-004 sobre protecao de main e revisao por pares ([#105](https://github.com/conformia-bndes/conformia-platform/issues/105)) ([658221f](https://github.com/conformia-bndes/conformia-platform/commit/658221fbd782aadecd7b936a97b61df6d49b3884))
* **samples:** adicionar PDFs de CRF, CNDT e licenca ambiental multipagina ([03b7b67](https://github.com/conformia-bndes/conformia-platform/commit/03b7b6746d203dd69e143a6599541d57b4c76107))
* **samples:** adicionar PDFs ficticios de CND conforme e nao conforme para demonstracao ([9b3441f](https://github.com/conformia-bndes/conformia-platform/commit/9b3441f87a945aa0a88c95d95a7b75baa620cb38))

## [0.3.0](https://github.com/conformia-bndes/conformia-platform/compare/v0.2.1...v0.3.0) (2026-11-07)


### Adicionado

* **db:** executar migrations Alembic antes da API e do worker ([c735097](https://github.com/conformia-bndes/conformia-platform/commit/c7350974c895b33651e3e1778e289cf871229c81))
* **db:** executar migrations Alembic antes da API e do worker ([85f54a7](https://github.com/conformia-bndes/conformia-platform/commit/85f54a7694f40642d4723dca77e39ffdd6dd29ad)), closes [#50](https://github.com/conformia-bndes/conformia-platform/issues/50)


### Corrigido

* **infra:** atualizar a base nginx do frontend para corrigir libexpat (Trivy) ([86a05e2](https://github.com/conformia-bndes/conformia-platform/commit/86a05e28297a28748a5a883ffcb8d1e2c37e7150))
* **infra:** atualizar apt e zlib1g na imagem do backend (Trivy) ([7eab2c7](https://github.com/conformia-bndes/conformia-platform/commit/7eab2c7139815619bf2f2f0811cb34b1ba0624ab))
* **infra:** atualizar apt e zlib1g na imagem do backend (Trivy) ([9c615ed](https://github.com/conformia-bndes/conformia-platform/commit/9c615ed3bc3d910bb2db058851eb603fe5adec27))
* **security:** padroes seguros de ENVIRONMENT e DEBUG com opt-in de acesso anonimo ([78c3240](https://github.com/conformia-bndes/conformia-platform/commit/78c324052f1f2811821d09723c139d184cedd68e))
* **security:** padroes seguros de ENVIRONMENT e DEBUG com opt-in de acesso anonimo ([7f660db](https://github.com/conformia-bndes/conformia-platform/commit/7f660db32689b8d171d8acee1e6c346cf123bc9c)), closes [#52](https://github.com/conformia-bndes/conformia-platform/issues/52)


### Documentacao

* corrigir acentuacao, quickstart e escopo dos RFs ([ca8aaf6](https://github.com/conformia-bndes/conformia-platform/commit/ca8aaf6347a4b726d177aabe5a849dbfd7a8be44))
* corrigir acentuacao, quickstart truncado e porta do make docs ([b88755b](https://github.com/conformia-bndes/conformia-platform/commit/b88755b6f3ed7a6b97f67448dfa69e6f534f9856))
* corrigir residuos de acentuacao e esclarecer escopo dos RFs ([c2836a1](https://github.com/conformia-bndes/conformia-platform/commit/c2836a1429bf99d30d4750d560429a64491f8452))

## [0.2.1](https://github.com/conformia-bndes/conformia-platform/compare/v0.2.0...v0.2.1) (2026-11-02)


### Corrigido

* **rules:** termo obrigatorio ausente vai para revisao manual (D2) ([95d08f9](https://github.com/conformia-bndes/conformia-platform/commit/95d08f9bced085131f0ed0e9a5c6ecd155cab72c))
* **rules:** termo obrigatorio ausente vai para revisao manual (D2) ([8129aa2](https://github.com/conformia-bndes/conformia-platform/commit/8129aa2149e5fadb06accd121c897b1a8d7e47f2)), closes [#91](https://github.com/conformia-bndes/conformia-platform/issues/91)
* **storage:** ping do MinIO cria o bucket ausente ([cfd3f13](https://github.com/conformia-bndes/conformia-platform/commit/cfd3f13ccd3811cb17353d4ff9c88f18d4b68f55))
* **upload:** leitura limitada do arquivo e erros sem detalhes internos ([7a937f8](https://github.com/conformia-bndes/conformia-platform/commit/7a937f8ac1c0b4e43263ca12d9bca09ca455b2a6))
* **upload:** limita leitura a MAX_FILE_SIZE+1 e torna genericas as mensagens de erro 400/500 ([844ff48](https://github.com/conformia-bndes/conformia-platform/commit/844ff488e1e05f6df37202a9b7a7fab98c1aced2))


### Documentacao

* registrar as decisoes D2 e D3 ([6b94449](https://github.com/conformia-bndes/conformia-platform/commit/6b94449701e9ed7c7e5bc6bbe7145b8a3464c8c2))
* registrar as decisoes D2 e D3 e fixar o Python 3.11 no Dependabot ([418f7bd](https://github.com/conformia-bndes/conformia-platform/commit/418f7bd4838304e20ca583eaa2a948fd3dc30bc0))

## [0.2.0](https://github.com/conformia-bndes/conformia-platform/compare/v0.1.0...v0.2.0) (2026-10-29)


### Adicionado

* **api:** implementar endpoint de consulta de processamento e extracao ([#22](https://github.com/conformia-bndes/conformia-platform/issues/22)) ([29fdda6](https://github.com/conformia-bndes/conformia-platform/commit/29fdda6bdff3d270b14374c031cda1c29afd82c3))
* **audit:** registrar SHA-256 do upload na trilha de auditoria ([863985c](https://github.com/conformia-bndes/conformia-platform/commit/863985c8cd5d17f5bd306f96a47e19457c419c8f))
* **auth:** identidade por chave de API pessoal com perfis ([8fcef81](https://github.com/conformia-bndes/conformia-platform/commit/8fcef81142a1434985d49955c2ef0db0c20085ba))
* **backend:** implementar modelos e api de processamento ([#22](https://github.com/conformia-bndes/conformia-platform/issues/22)) ([#31](https://github.com/conformia-bndes/conformia-platform/issues/31)) ([e39217b](https://github.com/conformia-bndes/conformia-platform/commit/e39217b62665ee7231a20d48e35566a89114f601))
* **docs:** aprimorar documentação com novos plugins e melhorias de interatividade ([b9e17ee](https://github.com/conformia-bndes/conformia-platform/commit/b9e17eede27663aeeb014d74e0a85754b5ec2c17))
* **idp:** implementar parser estruturado de entidades e evidencias documentais ([8d97c24](https://github.com/conformia-bndes/conformia-platform/commit/8d97c24c316fe102052cc1fadee217d0a3e2760a))
* **idp:** valida e integra pipeline de PDF nativo e digitalizado (OCR Tesseract) ([4fbcdca](https://github.com/conformia-bndes/conformia-platform/commit/4fbcdca153c12bd7da17c11b27971bc0dcd4f4dd))
* **mlops:** relatorio de evals, rastreio no MLflow e testes de LLM ([4c70449](https://github.com/conformia-bndes/conformia-platform/commit/4c70449daf68a16ae5ced3edf4a6fde0c1baa41a))
* **review:** revisao humana Maker-Checker com segregacao de funcoes ([6adb60f](https://github.com/conformia-bndes/conformia-platform/commit/6adb60fe972933b6659f4788fd3d0641c2486aa0))
* revisao humana Maker-Checker com chaves de API pessoais (RF09) ([0c4a9fe](https://github.com/conformia-bndes/conformia-platform/commit/0c4a9fee410eb5bc1d3e689aa835fd18f4650676))
* **schemas:** adicionar modelos pydantic v2 para extracao e documentos ([fd53f14](https://github.com/conformia-bndes/conformia-platform/commit/fd53f1466e0bd0c80c64f08858aa26e4118c8ca5))
* **toolchain:** integrar astral uv no workspace, dockerfile, makefile e ci ([8e5f52f](https://github.com/conformia-bndes/conformia-platform/commit/8e5f52f8176d47702f56dbd8c024e1e4ca73d189))
* **ui:** adotar design system minimalista e premium estilo apple para documentacao ([b22a889](https://github.com/conformia-bndes/conformia-platform/commit/b22a8893874f00dd914160abee159e9f3a8b94a3))
* **ui:** aprimorar landing page com hero section, bento grid, pipeline interativo e novo design system ([8f86922](https://github.com/conformia-bndes/conformia-platform/commit/8f86922542df7de8b0a34b83eeefd43281c38d5b))


### Corrigido

* **ai:** Maker-Checker fail-closed sem respostas simuladas ([dcd939c](https://github.com/conformia-bndes/conformia-platform/commit/dcd939c2c44b4f6bd85125dd61c1edddd196dd08))
* **backend:** inicializar storage_path para garantir fallback seguro quando minio estiver offline ([f79a612](https://github.com/conformia-bndes/conformia-platform/commit/f79a612a4a7f53cbaf3c74c879fc92eac3d7bda9))
* **ci:** configurar black com pyproject e migrar gitleaks para cli open-source ([fba27c8](https://github.com/conformia-bndes/conformia-platform/commit/fba27c831ac5b5ab7bfd2b6c7a5a20bb84287395))
* **ci:** remover filtros de caminho para evitar jobs pulados e estilizar botao do repositorio ([d16a716](https://github.com/conformia-bndes/conformia-platform/commit/d16a71661ec3a5d3abde37013a1c509df426c236))
* conformidade fail-closed (validade, tipologia, LLM e frontend) e plano de entrega 05/12 ([2627e87](https://github.com/conformia-bndes/conformia-platform/commit/2627e8730533bdce9f0dc5a0fe96510a40676f65))
* correcoes de ci lint, lockfiles, seguranca, alembic e regras de conformidade ([19b593a](https://github.com/conformia-bndes/conformia-platform/commit/19b593a806fff9ef03b9b356970b20398b9389aa))
* **db:** fixar driver psycopg2 na URL do PostgreSQL ([c6a8171](https://github.com/conformia-bndes/conformia-platform/commit/c6a817167c91f548f0d0b9343f40a7393d2b037a))
* **docs:** atualizar comando de sincronização de dependências para incluir todos os pacotes e extras ([5e2baae](https://github.com/conformia-bndes/conformia-platform/commit/5e2baaef59a51f20feeedf5977e22951ef33fb8b))
* **docs:** configurar pipeline oficial de deploy para github pages e ajustar nav ([e5a1d32](https://github.com/conformia-bndes/conformia-platform/commit/e5a1d32c352ca967b25ef83cb6e71178add151b7))
* **frontend:** remover dados simulados e exibir erros reais ([3c5f0e8](https://github.com/conformia-bndes/conformia-platform/commit/3c5f0e808f4f68be477c42c2b74007817aeba6e3))
* **rules:** exigir validade e escopar regras pela tipologia documental ([bcc3d7f](https://github.com/conformia-bndes/conformia-platform/commit/bcc3d7f90ef3275a89de6bd7e3cf8094aec22681))


### Seguranca

* **auth:** gravar a chave gerada em arquivo privado, fora do terminal ([f735c68](https://github.com/conformia-bndes/conformia-platform/commit/f735c68e0a6736e4f253eb553662910eae9ac568))
* **auth:** hash PBKDF2 com sal para as chaves de API pessoais ([9910502](https://github.com/conformia-bndes/conformia-platform/commit/991050255e21e528d86f13ec495bacfdbdddd05a))
* **deps:** corrigir dependencias com vulnerabilidades conhecidas ([4ca9e64](https://github.com/conformia-bndes/conformia-platform/commit/4ca9e64dbc0679fb52f8a5f5099a74a142db7e47))
* **deps:** elevar versoes minimas declaradas acima das vulneraveis ([0759d2c](https://github.com/conformia-bndes/conformia-platform/commit/0759d2ca7dcb278c4872a27aab7b65b01db15e5b))


### Refatoracao

* **compliance:** servico unico de avaliacao para worker e API ([7c2e00f](https://github.com/conformia-bndes/conformia-platform/commit/7c2e00fe22904acb8bbec4a5f8a74e25c4eb8310))


### Documentacao

* descrever as regras atuais de main e dev ([eb3f00c](https://github.com/conformia-bndes/conformia-platform/commit/eb3f00c2bcf316c4d51ca95fe2f8c36065e57b5f))
* **evals:** adiciona relatorio inicial de falhas do dataset sintetico ([a4238c5](https://github.com/conformia-bndes/conformia-platform/commit/a4238c5a97dd5087e9c3d9168c6a709bcb4cd853))
* **evals:** registra cobertura da verificacao de data ausente no relatorio ([363129f](https://github.com/conformia-bndes/conformia-platform/commit/363129ff1fc7c9ba968e46870678822c26652604))
* manter o texto dentro dos cartoes das grades ([74a7909](https://github.com/conformia-bndes/conformia-platform/commit/74a7909ec92fde44617b362718604073d246cf05))
* ortografia, navegacao por tarefa e guias de DevOps, MLOps e governanca ([beb4613](https://github.com/conformia-bndes/conformia-platform/commit/beb46132cf8e371ca90ddaf68986c1446b71cc9a))
* **planning:** integrar planejamento inicial do projeto e navegacao no mkdocs ([d73d209](https://github.com/conformia-bndes/conformia-platform/commit/d73d2097bc894f8e6a7562b008ad29070358cba9))
* **planning:** plano de entrega, backlog e relatorio de validacao ([ba34a3a](https://github.com/conformia-bndes/conformia-platform/commit/ba34a3a7817ad1e6969f95fd00ebd455ae63b17e))
* **planning:** registrar build estrito da documentacao aprovado ([debed4c](https://github.com/conformia-bndes/conformia-platform/commit/debed4c7bf497e89d66f171307591996cb230c70))
* **portal:** reestruturar documentacao em capitulos modulares, animacoes css e adrs ([f8ffd01](https://github.com/conformia-bndes/conformia-platform/commit/f8ffd01ff95beaf924ae26b95cceb85250d7a116))
* refactor code structure for improved readability and maintainability ([17c4e34](https://github.com/conformia-bndes/conformia-platform/commit/17c4e344d84e209eb088ad652579c7c28e221ee8))
* referencia da API de revisao e planejamento apos decisao D1 ([f744697](https://github.com/conformia-bndes/conformia-platform/commit/f744697f8801e0e614dfdd0ad03a39310a8a2b01))
* Refine documentation in requirements and sprints-roadmap ([b33935e](https://github.com/conformia-bndes/conformia-platform/commit/b33935e6a1adf690ae47d4ad60c13e02987464c8))
* regras atuais de main e dev e texto dentro dos cartoes ([2de4660](https://github.com/conformia-bndes/conformia-platform/commit/2de4660041ea1e0e884fc1c3c686c71038355d73))
* reorganizar a documentacao e alinhar o conteudo ao codigo ([f1f4cfd](https://github.com/conformia-bndes/conformia-platform/commit/f1f4cfd9be0c2784c1b35fd273ae607eb543fafe)), closes [#61](https://github.com/conformia-bndes/conformia-platform/issues/61)
* reorganizar a documentacao, alinhar ao codigo e verificar o site no build ([aee9eda](https://github.com/conformia-bndes/conformia-platform/commit/aee9eda4c6d8c717940abcd1bb0bf2b876373f4f))
* verificar o site gerado e tornar legiveis os fluxos longos ([5093ff6](https://github.com/conformia-bndes/conformia-platform/commit/5093ff6c5c00858711d009b57ca1261b987ab5ac))

## [Unreleased]

### Adicionado
- Setup fundacional do monorepo Conform.IA BNDES Platform.
- Backend FastAPI com modulos para IDP, Rules Engine, AI Maker-Checker e DB.
- Integracao de armazenamento de objetos MinIO para ingestao de documentos.
- Pipeline de processamento assincrono Celery com broker Redis.
- Motor de regras deterministicas com suporte a regex_patterns e validade temporal.
- Pipeline de benchmarks continuos em evals/eval_pipeline.py.
- Frontend SPA com React 18, TypeScript, Tailwind CSS e Lucide Icons.
- Suite de testes Vitest para o frontend.
- Migracoes estruturadas de banco de dados via Alembic.
- Camada de autenticacao e seguranca baseline com API Key.
- Configuracao de infraestrutura Docker Compose multi-container.
- Documentacao tecnica completa com MkDocs Material e ADRs.
- Governanca de repositorio com CODEOWNERS, templates de issue/PR, dependabot e workflows CI/CD.
