# ThermoSense IC V2

Painel de temperatura da Iniciação Científica. A API FastAPI recebe as medições, registra o horário de recebimento em UTC e salva o histórico. O painel mostra esse horário no fuso da Bahia e apresenta as leituras reais e simuladas em cartões, gráfico e tabela.

## Rodar no Windows

Abra esta pasta no VS Code. No terminal PowerShell, com Python 3.13 instalado, rode:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DEVICE_API_KEY = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:ALLOW_SIMULATED = '1'
.\.venv\Scripts\python.exe -m uvicorn main:app
```

Abra [o painel local](http://127.0.0.1:8000/) ou [a documentação interativa da API](http://127.0.0.1:8000/docs). O SQLite cria o arquivo `thermosense.db` na pasta do projeto. O banco e os arquivos locais de segredos ficam fora do Git.

Para testar sem o ESP32, pressione **Ctrl+C** para parar o servidor. No mesmo terminal, use `$env:DEVICE_API_KEY` para consultar a chave dessa sessão. Inicie o servidor novamente com o comando `uvicorn` acima e abra `/docs`.

1. Clique em **Authorize** e informe a chave.
2. Expanda **POST /api/readings**, clique em **Try it out** e envie `{"temperature_c": 25.4, "simulated": true}` com **Execute**.
3. Volte ao painel e confira o cartão **Última simulação**. Repita com outra temperatura para ver mais pontos no gráfico.

## Integração com o ESP32

Mantenha o firmware V1 em uso no endereço local `172.31.166.79`. Faça a integração em uma cópia separada do sketch e teste antes de trocar o firmware em uso.

Na V2, o ESP32 envia `POST /api/readings` para o servidor, com `Content-Type: application/json` e `X-API-Key` igual à variável `DEVICE_API_KEY` do servidor. Exemplo de corpo para uma leitura válida do DS18B20:

```json
{"temperature_c": 25.4}
```

Envie apenas as leituras válidas do sensor. A API aceita de −55 a 125 °C e devolve `201` com o identificador e a data de recebimento. `401` indica chave ausente ou inválida. `422` indica corpo fora do formato ou temperatura fora da faixa. Guarde a chave em um arquivo local fora do Git e use HTTPS no Render, com validação do certificado no ESP32.

O campo `simulated: true` é reservado aos testes. Esses envios exigem a chave e `ALLOW_SIMULATED=1`. O servidor deixa essa opção desabilitada por padrão.

## Configuração no Render

No [assistente de Blueprints do Render](https://dashboard.render.com/blueprint/new?repo=https%3A%2F%2Fgithub.com%2FIC-DO-JOJO%2FPainel-web), conecte o repositório e selecione a branch `main`. O arquivo `render.yaml` configura um serviço web Python, a verificação `/health` e o PostgreSQL na mesma região. Confira os recursos antes de aplicar.

O Render gera `DEVICE_API_KEY` no serviço e preenche `DATABASE_URL` com a conexão interna do banco. A tabela é criada na inicialização. SQLite e PostgreSQL são bancos independentes. A troca de configuração começa com um histórico vazio no Postgres, e uma importação explícita é necessária se você quiser levar o histórico local.

O serviço exige PostgreSQL no Render porque o disco local é efêmero. O Postgres gratuito do Render expira após 30 dias. Para conservar o histórico da pesquisa além desse período, escolha um banco persistente com política de backup. O dashboard e as consultas são públicos quando o serviço web é público. A chave protege os envios.

[Guia de FastAPI no Render](https://render.com/docs/deploy-fastapi) · [Limites do plano gratuito](https://render.com/docs/free)
