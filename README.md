# Reels Lab

Ferramenta interna para testar versões de vídeos curtos no Instagram. O projeto é uma implementação independente baseada na engenharia reversa do fluxo observável do [Reeep.it](https://reeep.it/).

## Escopo inicial

1. Enviar um vídeo próprio.
2. Gerar três variantes com ganchos de abertura diferentes, mantendo o restante do vídeo igual.
3. Pré-visualizar e aprovar as variantes que serão publicadas.
4. Publicar as versões aprovadas como Reels de teste em uma conta da operação.
5. Comparar visualizações e alcance após o mesmo intervalo desde a publicação.

## Validação técnica

O primeiro teste é publicar um Reel de teste e recuperar suas métricas em uma conta profissional da operação. A implementação pode usar o [FFmpeg](https://github.com/FFmpeg/FFmpeg) para renderização e a API oficial da Meta para publicação e métricas. O [Postiz](https://github.com/gitroomhq/postiz-app) é uma opção para reaproveitar o agendamento e a conexão com o Instagram.

## Rodar a versão local

Requer Python 3.9+ e os executáveis `ffmpeg` e `ffprobe` no PATH.
O FFmpeg precisa oferecer o filtro `drawtext` e o encoder `libx264`.

```sh
python3 app.py
```

Abra [o Reels Lab local](http://127.0.0.1:8765/), escolha um vídeo de até
3 minutos e 300 MB e preencha os três ganchos. O texto aparece nos
primeiros três segundos. As variantes verticais usam 1080 × 1920 por padrão (defina `REELS_LAB_SIZE=720x1280` para outro
tamanho) e a mesma edição e áudio entre si. Revise no painel e baixe os MP4s para
publicar manualmente.

Os arquivos de saída ficam em `renders/` nesta máquina. O servidor
escuta apenas em `127.0.0.1`. O fluxo funciona sem conectar uma conta
Meta. A publicação automática e a coleta de métricas são etapas futuras.

## Teste com vídeo real

A geração e a exportação locais foram validadas com um vídeo vertical de
35,3 segundos. O Reels Lab gerou três MP4s de 720 × 1280 a 30 fps, com
texto diferente nos primeiros três segundos e áudio AAC idêntico entre
as variantes. Os quadros de abertura foram revisados no Mac.

A revisão no celular está pendente. Nenhum Reel foi publicado.
