"""
============================================================
BOT DE CONSULTA DE PROCESSOS JURÍDICOS - WHATSAPP
WhatsApp Business API + API Escavador + Resumo Inteligente (IA)
============================================================

Este bot permite que qualquer pessoa consulte processos
jurídicos pelo número CNJ diretamente no WhatsApp.

Instruções:
1. Configure as variáveis de ambiente
2. Faça deploy no Railway ou outro servidor
3. Configure o Webhook no Meta for Developers
============================================================
"""

import os
import re
import logging
import requests
from flask import Flask, request, jsonify

# Configuração de logs
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ============================================================
# CONFIGURAÇÕES (via variáveis de ambiente)
# ============================================================

# WhatsApp Business API
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "")
WHATSAPP_PHONE_ID = os.environ.get("WHATSAPP_PHONE_ID", "")
WEBHOOK_VERIFY_TOKEN = os.environ.get("WEBHOOK_VERIFY_TOKEN", "meu_token_secreto")

# API do Escavador
ESCAVADOR_TOKEN = os.environ.get("ESCAVADOR_TOKEN", "")

# Flask App
app = Flask(__name__)

# ============================================================
# FUNÇÕES DE CONSULTA À API DO ESCAVADOR
# ============================================================

def get_escavador_headers():
    """Retorna os headers para requisições à API do Escavador."""
    return {
        "Authorization": f"Bearer {ESCAVADOR_TOKEN}",
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json"
    }


def consultar_processo_escavador(numero_cnj: str) -> dict:
    """Consulta um processo na API do Escavador."""
    url = f"https://api.escavador.com/api/v2/processos/numero_cnj/{numero_cnj}"
    
    try:
        resposta = requests.get(url, headers=get_escavador_headers(), timeout=30)
        
        if resposta.status_code == 200:
            return {"sucesso": True, "dados": resposta.json()}
        elif resposta.status_code == 404:
            return {"sucesso": False, "erro": "Processo não encontrado na base de dados."}
        elif resposta.status_code == 401:
            return {"sucesso": False, "erro": "Erro de autenticação. Contate o administrador."}
        else:
            return {"sucesso": False, "erro": f"Erro ao consultar: {resposta.status_code}"}
            
    except requests.exceptions.Timeout:
        return {"sucesso": False, "erro": "Tempo de espera esgotado. Tente novamente."}
    except requests.exceptions.RequestException as e:
        logger.error(f"Erro na requisição: {e}")
        return {"sucesso": False, "erro": "Erro de conexão. Tente novamente mais tarde."}


def solicitar_resumo_ia(numero_cnj: str) -> dict:
    """Solicita a geração do resumo inteligente de um processo."""
    url = f"https://api.escavador.com/api/v2/processos/numero_cnj/{numero_cnj}/ia/resumo/solicitar-atualizacao"
    
    try:
        resposta = requests.post(url, headers=get_escavador_headers(), timeout=30)
        if resposta.status_code == 200:
            return {"sucesso": True, "dados": resposta.json()}
        else:
            return {"sucesso": False, "erro": f"Erro: {resposta.status_code}"}
    except requests.exceptions.RequestException as e:
        logger.error(f"Erro ao solicitar resumo: {e}")
        return {"sucesso": False, "erro": "Erro de conexão."}


def obter_resumo_ia(numero_cnj: str) -> dict:
    """Obtém o resumo inteligente de um processo."""
    url = f"https://api.escavador.com/api/v2/processos/numero_cnj/{numero_cnj}/ia/resumo"
    
    try:
        resposta = requests.get(url, headers=get_escavador_headers(), timeout=30)
        
        if resposta.status_code == 200:
            dados = resposta.json()
            return {"sucesso": True, "resumo": dados.get("conteudo", "Resumo não disponível.")}
        elif resposta.status_code == 404:
            return {"sucesso": False, "erro": "Resumo ainda não disponível."}
        else:
            return {"sucesso": False, "erro": f"Erro: {resposta.status_code}"}
    except requests.exceptions.RequestException as e:
        logger.error(f"Erro ao obter resumo: {e}")
        return {"sucesso": False, "erro": "Erro de conexão."}


def consultar_processo_com_resumo(numero_cnj: str) -> dict:
    """Consulta um processo e tenta obter o resumo inteligente."""
    resultado_processo = consultar_processo_escavador(numero_cnj)
    
    if not resultado_processo.get("sucesso"):
        return resultado_processo
    
    resultado_resumo = obter_resumo_ia(numero_cnj)
    
    if resultado_resumo.get("sucesso"):
        resultado_processo["resumo"] = resultado_resumo.get("resumo")
        resultado_processo["resumo_disponivel"] = True
    else:
        solicitar_resumo_ia(numero_cnj)
        resultado_processo["resumo"] = None
        resultado_processo["resumo_disponivel"] = False
        resultado_processo["resumo_solicitado"] = True
    
    return resultado_processo


def validar_numero_cnj(texto: str) -> bool:
    """Valida se o texto está no formato de número CNJ."""
    padrao = r'^\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}$'
    return bool(re.match(padrao, texto.strip()))


# ============================================================
# FUNÇÕES DE FORMATAÇÃO DE MENSAGENS
# ============================================================

def formatar_resposta_processo(dados: dict) -> str:
    """Formata os dados do processo para exibição no WhatsApp."""
    if not dados.get("sucesso"):
        return f"❌ {dados.get('erro')}"
    
    processo = dados.get("dados", {})
    
    numero = processo.get("numero_cnj", "Não informado")
    titulo_ativo = processo.get("titulo_polo_ativo", "Não informado")
    titulo_passivo = processo.get("titulo_polo_passivo", "Não informado")
    
    mensagem = f"""⚖️ *CONSULTA DE PROCESSO*
━━━━━━━━━━━━━━━━━━━━

📋 *Número CNJ:*
{numero}

👤 *Polo Ativo (Autor):*
{titulo_ativo}

👥 *Polo Passivo (Réu):*
{titulo_passivo}

"""
    
    fontes = processo.get("fontes", [])
    if fontes:
        mensagem += "📁 *Tramitação:*\n"
        
        for fonte in fontes[:3]:
            tribunal = fonte.get("tribunal", {})
            tribunal_nome = tribunal.get('sigla', 'N/A')
            grau = fonte.get('grau_formatado', 'N/A')
            ultima_mov = fonte.get('data_ultima_movimentacao', 'N/A')
            qtd_mov = fonte.get('quantidade_movimentacoes', 0)
            
            mensagem += f"""
🏛️ *{tribunal_nome}* - {grau}
📅 Última mov.: {ultima_mov}
📊 Movimentações: {qtd_mov}
"""
        
        if len(fontes) > 3:
            mensagem += f"\n_... e mais {len(fontes) - 3} tribunais_\n"
    
    if dados.get("resumo_disponivel") and dados.get("resumo"):
        mensagem += f"""
━━━━━━━━━━━━━━━━━━━━

🤖 *RESUMO INTELIGENTE (IA):*

{dados.get("resumo")}
"""
    elif dados.get("resumo_solicitado"):
        mensagem += """
━━━━━━━━━━━━━━━━━━━━

🤖 *RESUMO INTELIGENTE:*
⏳ _Resumo sendo gerado... Envie o número novamente em alguns minutos._
"""
    
    mensagem += """
━━━━━━━━━━━━━━━━━━━━
💡 _Dados: Escavador_"""
    
    return mensagem


def mensagem_boas_vindas() -> str:
    """Retorna a mensagem de boas-vindas."""
    return """👋 *Bem-vindo ao Bot de Consulta de Processos!*

Este bot permite consultar informações de processos jurídicos de forma rápida.

━━━━━━━━━━━━━━━━━━━━

*Como usar:*

1️⃣ Envie o número do processo no formato CNJ:
0000000-00.0000.0.00.0000

2️⃣ Aguarde alguns segundos

3️⃣ Receba as informações + resumo inteligente!

━━━━━━━━━━━━━━━━━━━━

📝 *Exemplo:*
0018063-19.2013.8.26.0002

Envie *ajuda* para mais informações."""


def mensagem_ajuda() -> str:
    """Retorna a mensagem de ajuda."""
    return """📚 *AJUDA - Como consultar processos*

━━━━━━━━━━━━━━━━━━━━

*O que é o número CNJ?*

É o número único que identifica cada processo judicial no Brasil:

NNNNNNN-DD.AAAA.J.TR.OOOO

• NNNNNNN = Número sequencial
• DD = Dígito verificador
• AAAA = Ano de início
• J = Segmento do Judiciário
• TR = Tribunal
• OOOO = Unidade de origem

━━━━━━━━━━━━━━━━━━━━

*Comandos:*
• Envie um número CNJ para consultar
• Envie *menu* para ver opções
• Envie *ajuda* para ver esta mensagem

━━━━━━━━━━━━━━━━━━━━

*Onde encontrar o número?*
• Na intimação ou citação
• No site do tribunal
• Com seu advogado"""


def mensagem_formato_invalido() -> str:
    """Retorna mensagem de formato inválido."""
    return """❌ *Formato inválido!*

O número do processo deve estar no formato CNJ:
0000000-00.0000.0.00.0000

📝 *Exemplo válido:*
0018063-19.2013.8.26.0002

Envie *ajuda* para mais informações."""


# ============================================================
# FUNÇÕES DO WHATSAPP API
# ============================================================

def enviar_mensagem_whatsapp(telefone: str, mensagem: str) -> bool:
    """Envia uma mensagem via WhatsApp Business API."""
    url = f"https://graph.facebook.com/v18.0/{WHATSAPP_PHONE_ID}/messages"
    
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": telefone,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": mensagem
        }
    }
    
    try:
        resposta = requests.post(url, headers=headers, json=payload, timeout=30)
        
        if resposta.status_code == 200:
            logger.info(f"Mensagem enviada para {telefone}")
            return True
        else:
            logger.error(f"Erro ao enviar mensagem: {resposta.status_code} - {resposta.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Erro na requisição: {e}")
        return False


def processar_mensagem(telefone: str, texto: str):
    """Processa uma mensagem recebida e envia a resposta."""
    texto_lower = texto.strip().lower()
    
    # Comandos especiais
    if texto_lower in ["oi", "olá", "ola", "hi", "hello", "inicio", "início", "start", "menu"]:
        enviar_mensagem_whatsapp(telefone, mensagem_boas_vindas())
        return
    
    if texto_lower in ["ajuda", "help", "?"]:
        enviar_mensagem_whatsapp(telefone, mensagem_ajuda())
        return
    
    # Verifica se é um número de processo
    if validar_numero_cnj(texto.strip()):
        # Envia mensagem de aguarde
        enviar_mensagem_whatsapp(telefone, "🔍 *Consultando processo...*\n\n⏳ Aguarde um momento...")
        
        # Consulta o processo
        resultado = consultar_processo_com_resumo(texto.strip())
        resposta = formatar_resposta_processo(resultado)
        
        enviar_mensagem_whatsapp(telefone, resposta)
    else:
        # Formato inválido
        enviar_mensagem_whatsapp(telefone, mensagem_formato_invalido())


# ============================================================
# ROTAS DO FLASK (WEBHOOK)
# ============================================================

@app.route("/", methods=["GET"])
def home():
    """Rota inicial para verificar se o servidor está online."""
    return jsonify({
        "status": "online",
        "message": "Bot de Consulta de Processos - WhatsApp",
        "version": "1.0"
    })


@app.route("/webhook", methods=["GET"])
def verificar_webhook():
    """
    Verificação do Webhook pelo Facebook/Meta.
    Necessário para configurar o webhook no painel do Meta.
    """
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")
    
    if mode == "subscribe" and token == WEBHOOK_VERIFY_TOKEN:
        logger.info("Webhook verificado com sucesso!")
        return challenge, 200
    else:
        logger.warning("Falha na verificação do webhook")
        return "Forbidden", 403


@app.route("/webhook", methods=["POST"])
def receber_mensagem():
    """
    Recebe mensagens do WhatsApp via Webhook.
    """
    try:
        dados = request.get_json()
        
        if not dados:
            return jsonify({"status": "error", "message": "No data"}), 400
        
        # Extrai informações da mensagem
        entry = dados.get("entry", [])
        
        for item in entry:
            changes = item.get("changes", [])
            
            for change in changes:
                value = change.get("value", {})
                messages = value.get("messages", [])
                
                for message in messages:
                    # Extrai telefone e texto
                    telefone = message.get("from", "")
                    
                    # Verifica o tipo de mensagem
                    msg_type = message.get("type", "")
                    
                    if msg_type == "text":
                        texto = message.get("text", {}).get("body", "")
                        
                        if telefone and texto:
                            logger.info(f"Mensagem recebida de {telefone}: {texto}")
                            processar_mensagem(telefone, texto)
        
        return jsonify({"status": "ok"}), 200
        
    except Exception as e:
        logger.error(f"Erro ao processar webhook: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================
# INICIALIZAÇÃO
# ============================================================

if __name__ == "__main__":
    print("=" * 50)
    print("   BOT DE CONSULTA DE PROCESSOS - WHATSAPP")
    print("   WhatsApp Business API + Escavador")
    print("   Iniciando...")
    print("=" * 50)
    
    # Verifica configurações
    if not WHATSAPP_TOKEN:
        print("⚠️  AVISO: WHATSAPP_TOKEN não configurado!")
    if not WHATSAPP_PHONE_ID:
        print("⚠️  AVISO: WHATSAPP_PHONE_ID não configurado!")
    if not ESCAVADOR_TOKEN:
        print("⚠️  AVISO: ESCAVADOR_TOKEN não configurado!")
    
    # Obtém a porta do ambiente (Railway define automaticamente)
    port = int(os.environ.get("PORT", 5000))
    
    print(f"✅ Servidor iniciando na porta {port}")
    print("=" * 50)
    
    # Inicia o servidor
    app.run(host="0.0.0.0", port=port, debug=False)
