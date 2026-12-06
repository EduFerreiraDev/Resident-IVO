import glfw
from OpenGL.GL import *
import OpenGL.GL.shaders as gls
import numpy as np
import ctypes
import glm
from pathlib import Path

from src.core.camera import Camera
from src.core.interface import Interface
from src.entities.cubo import Cubo
from src.game.validacao import Validacao
from src.entities.laboratorio import construir_laboratorio, POSICAO_INTERRUPTOR, POSICAO_ALERTA
from src.game.organizador import Organizador
from src.entities.cubo import INDICES_ARESTAS
from src.game.experimento import ExperimentoCores

# Define os oito vértices do cubo unitário, usados como geometria-base de todos os objetos 3D.
vertices = [
    (1, 1, 1), (-1, 1, 1), (-1, -1, 1), (1, -1, 1),
    (1, 1, -1), (-1, 1, -1), (-1, -1, -1), (1, -1, -1)
]
# Cada trio de índices forma um triângulo; dois triângulos formam cada face do cubo.
indices = [
    (0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7),
    (0, 1, 5), (0, 5, 4), (2, 3, 7), (2, 7, 6),
    (1, 2, 6), (1, 6, 5), (0, 3, 7), (0, 7, 4)
]

# Converte os vértices para o formato numérico float32 esperado pelo OpenGL.
vertices_array = np.array(vertices, dtype=np.float32)
# Achata a lista de triângulos em uma sequência de índices para o buffer de elementos.
indices_array = np.array(indices, dtype=np.uint8).flatten()
total_indices = indices_array.size

# Variáveis globais de controle
vaoId, shaderId = 0, 0
ebo_triangulos_id, ebo_arestas_id = 0, 0
modelo_loc, visualizacao_loc, projecao_loc, cor_loc = -1, -1, -1, -1
camera_loc, direcao_loc, primeira_pessoa_loc, tempo_loc = -1, -1, -1, -1
projecao = glm.mat4(1.0)
cubos = []
objetos_moveis = []
camera = Camera()

#Estado da iluminação do teto
lampada_ligada = False
#Estado da iluminação do teto
lanterna_ligada = True

#Posicao lampada
POSICAO_LAMPADA = (0.0, 2.25, 0.0)

arrastando_mouse = False
mouse_x_anterior, mouse_y_anterior = 0.0, 0.0
organizador = None
objeto_selecionado = None
objeto_hover = None
frascos_selecionados = []
validacao = None
interface = None
mostrar_destinos = True
ajuda = True
luz_bancada = True
destinos = []

# Alterna entre cursor livre (interface/organização) e cursor capturado (exploração em primeira pessoa).
def configurar_cursor(window, modo_primeira_pessoa):
    global mouse_x_anterior, mouse_y_anterior

    modo_cursor = (
        glfw.CURSOR_DISABLED
        if modo_primeira_pessoa
        else glfw.CURSOR_NORMAL
    )
    glfw.set_input_mode(window, glfw.CURSOR, modo_cursor)
    mouse_x_anterior, mouse_y_anterior = glfw.get_cursor_pos(window)

# Trata o clique esquerdo: seleciona e inicia o arraste de equipamentos, ou finaliza o arraste ao soltar.
def mouse_button_callback(window, button, action, mods):
    global arrastando_mouse, mouse_x_anterior, mouse_y_anterior
    global objeto_selecionado, objeto_hover

    if validacao is None:
        return
    if button != glfw.MOUSE_BUTTON_LEFT:
        return

    if action == glfw.PRESS:
        arrastando_mouse = True
        mouse_x_anterior, mouse_y_anterior = glfw.get_cursor_pos(window)
        objeto_selecionado = None
        objeto_hover = None

        if not camera.modo_primeira_pessoa and validacao.estado == 'organizacao':
            largura, altura = glfw.get_window_size(window)
            objeto_selecionado = organizador.selecionar(
                mouse_x_anterior,
                mouse_y_anterior,
                largura,
                altura,
                camera,
                projecao,
            )

            if objeto_selecionado is not None:
                iniciou_arraste = organizador.iniciar_arraste(
                    objeto_selecionado,
                    mouse_x_anterior,
                    mouse_y_anterior,
                    largura,
                    altura,
                    camera,
                    projecao,
                )

                if not iniciou_arraste:
                    objeto_selecionado = None

    elif action == glfw.RELEASE:
        arrastando_mouse = False
        objeto = organizador.encerrar_arraste()
        if objeto is not None:
            if objeto.destino is None:
                validacao.mensagem = 'Caixa decorativa reposicionada.'
            elif validacao.correto(objeto):
                validacao.mensagem = objeto.nome + ': posicao correta!'
            else:
                validacao.mensagem = objeto.nome + ': ajuste o destino e a orientacao.'
            if validacao.organizado:
                validacao.mensagem = 'Laboratorio organizado! Pressione Enter para iniciar o experimento.'

        if not camera.modo_primeira_pessoa:
            mouse_x, mouse_y = glfw.get_cursor_pos(window)
            largura, altura = glfw.get_window_size(window)
            objeto_hover = organizador.selecionar(
                mouse_x,
                mouse_y,
                largura,
                altura,
                camera,
                projecao,
            )
        else:
            objeto_hover = None

# Atualiza a câmera com o movimento do mouse ou reposiciona o objeto que está sendo arrastado.
def cursor_position_callback(window, xpos, ypos):
    global mouse_x_anterior, mouse_y_anterior, objeto_hover
    diferenca_x = xpos - mouse_x_anterior
    diferenca_y = ypos - mouse_y_anterior
    mouse_x_anterior, mouse_y_anterior = xpos, ypos
    sensibilidade = 0.25

    if camera.modo_primeira_pessoa:
        camera.fp_yaw += diferenca_x * sensibilidade
        camera.fp_pitch = max(-89.0, min(89.0, camera.fp_pitch - diferenca_y * sensibilidade))
        camera.atualizar_view()
        objeto_hover = None
        return

    if not arrastando_mouse and validacao.estado == 'organizacao':
        largura, altura = glfw.get_window_size(window)
        objeto_hover = organizador.selecionar(
            xpos,
            ypos,
            largura,
            altura,
            camera,
            projecao,
        )

    if not arrastando_mouse:
        return

    if objeto_selecionado is not None:
        largura, altura = glfw.get_window_size(window)
        organizador.atualizar_arraste(
            xpos,
            ypos,
            largura,
            altura,
            camera,
            projecao,
        )
        return

    camera.yaw -= diferenca_x * sensibilidade
    camera.pitch -= diferenca_y * sensibilidade
    camera.atualizar_orbita()

# Centraliza os comandos do teclado: modos de câmera, iluminação, transformações e interação com o experimento.
def key_callback(window, key, scancode, action, mods):
    if action not in (glfw.PRESS, glfw.REPEAT): return

    global lampada_ligada, lanterna_ligada, luz_bancada, mostrar_destinos, ajuda
    global arrastando_mouse, objeto_hover, objeto_selecionado
    if key == glfw.KEY_ESCAPE:
        glfw.set_window_should_close(window, True)
        return
    if action == glfw.PRESS:
        if key == glfw.KEY_H:
            ajuda = not ajuda
            validacao.mensagem = '3 organizar | Arrastar mover | Q/R girar | Z/X escala | L/B luz | G destinos | Enter experimento'
            return
        if key == glfw.KEY_F:
            lanterna_ligada = not lanterna_ligada
            return
        if key == glfw.KEY_G:
            mostrar_destinos = not mostrar_destinos
            return
        if key == glfw.KEY_L:
            lampada_ligada = not lampada_ligada
            return
        if key == glfw.KEY_B:
            luz_bancada = not luz_bancada
            return
        if key == glfw.KEY_ENTER:
            if organizador.objeto_arrastado is not None:
                organizador.encerrar_arraste()
            arrastando_mouse = False
            objeto_hover = None
            validacao.iniciar_experimento(glfw.get_time())
            return
    if key in (glfw.KEY_Q, glfw.KEY_R, glfw.KEY_Z, glfw.KEY_X):
        if validacao.estado != 'organizacao' or camera.modo_primeira_pessoa:
            return
        if objeto_selecionado is None:
            validacao.mensagem = 'Selecione um equipamento com o mouse primeiro.'
            return
        graus = -15 if key == glfw.KEY_Q else 15 if key == glfw.KEY_R else 0
        fator = 0.9 if key == glfw.KEY_Z else 1.1 if key == glfw.KEY_X else 1
        if not organizador.transformar(objeto_selecionado, graus, fator):
            validacao.mensagem = 'Transformacao bloqueada: objeto atingiria outro objeto ou a sala.'
        else:
            validacao.mensagem = 'Transformacao aplicada. Confira a orientacao indicada.'
        return

    #interação com o interruptor

    if key == glfw.KEY_E and action == glfw.PRESS:

        if not camera.modo_primeira_pessoa:
            return

        # Verificar qual objeto está na mira
        largura, altura = glfw.get_window_size(window)

        # Faz uma seleção usando o centro da tela, que funciona como mira no modo de primeira pessoa.
        objeto_alvo = organizador.selecionar(
            largura / 2,
            altura / 2,
            largura,
            altura,
            camera,
            projecao,
        )

        if objeto_alvo is not None:
            identificador = objeto_alvo.identificador

            # Interacao com frascos e bequer
            if identificador in ExperimentoCores.CORES_FRASCOS or identificador == 'bequer':

                if validacao.estado != 'preparado':
                    validacao.mensagem = 'Aguarde a preparacao do ambiente.'
                    return

                # Selecionar frascos
                if identificador in ExperimentoCores.CORES_FRASCOS:

                    if identificador in frascos_selecionados:
                        validacao.mensagem = 'Esse frasco ja foi selecionado.'
                        return

                    if len(frascos_selecionados) < 2:
                        frascos_selecionados.append(identificador)

                        cor = ExperimentoCores.CORES_FRASCOS[identificador]

                        validacao.mensagem = (
                            f'Frasco {cor} selecionado! '
                            f'({len(frascos_selecionados)}/2)'
                        )

                    return

                # Selecionar o bequer e realizar a mistura
                if identificador == 'bequer':

                    if len(frascos_selecionados) < 2:
                        validacao.mensagem = 'Selecione os dois frascos primeiro.'
                        return

                    # Calcula a cor da mistura a partir dos dois frascos escolhidos.
                    cor_resultante = ExperimentoCores.misturar(
                        frascos_selecionados[0],
                        frascos_selecionados[1]
                    )

                    if cor_resultante is None:
                        validacao.mensagem = 'Combinacao de cores invalida.'
                        return

                    bequer = validacao.por_id['bequer']
                    bequer.partes[-1].cor = cor_resultante

                    # Liberar os frascos para uma nova mistura
                    frascos_selecionados.clear()

                    validacao.mensagem = 'Mistura realizada! Selecione outros dois frascos.'

                    return




    if key in (glfw.KEY_1, glfw.KEY_3):
        arrastando_mouse = False
        organizador.encerrar_arraste()
        objeto_hover = None
    if key == glfw.KEY_1:
        if not camera.modo_primeira_pessoa:
            camera.modo_primeira_pessoa = True
        configurar_cursor(window, True)
        camera.atualizar_view()
        atualizar_projecao(*glfw.get_framebuffer_size(window))
        return
    if key == glfw.KEY_3:
        if camera.modo_primeira_pessoa:
            camera.modo_primeira_pessoa = False
            configurar_cursor(window, False)
        camera.atualizar_view()
        atualizar_projecao(*glfw.get_framebuffer_size(window))
        return

    passo = 0.25
    movimentos = {
        glfw.KEY_LEFT: glm.vec3(-passo, 0.0, 0.0),
        glfw.KEY_RIGHT: glm.vec3(passo, 0.0, 0.0),
        glfw.KEY_UP: glm.vec3(0.0, passo, 0.0),
        glfw.KEY_DOWN: glm.vec3(0.0, -passo, 0.0),
    }
    if key in movimentos:
        camera.pos += movimentos[key]
        camera.alvo += movimentos[key]
        camera.atualizar_view()

# Controla o zoom da câmera orbital pela roda do mouse.
def scroll_callback(window, xoffset, yoffset):
    if camera.modo_primeira_pessoa or yoffset == 0: return
    fator = 0.9 if yoffset > 0 else 1.1
    camera.distancia = max(3.0, min(30.0, camera.distancia * fator))
    camera.atualizar_orbita()

# Recalcula a matriz de projeção perspectiva quando a janela muda de tamanho ou de modo.
def atualizar_projecao(largura, altura):
    global projecao
    if altura == 0: return
    fov = 55.0 if camera.modo_primeira_pessoa else 45.0
    projecao = glm.perspective(glm.radians(fov), largura / altura, 0.1, 100.0)
    glViewport(0, 0, largura, altura)

# Inicializa os recursos gráficos: buffers, shaders, uniformes e objetos do laboratório.
def carregar_textura_parede(caminho):
    # Lê um arquivo PPM (P6) sem dependências extras: cabeçalho em texto e pixels RGB.
    dados = Path(caminho).read_bytes()
    campos, pos = [], 0
    while len(campos) < 4:
        while dados[pos:pos + 1].isspace():
            pos += 1
        if dados[pos:pos + 1] == b'#':
            pos = dados.index(b'\n', pos)
            continue
        fim = pos
        while not dados[fim:fim + 1].isspace():
            fim += 1
        campos.append(dados[pos:fim])
        pos = fim
    largura, altura = int(campos[1]), int(campos[2])
    pixels = np.frombuffer(dados, np.uint8, largura * altura * 3, pos + 1)
    # Inverte as linhas, pois o OpenGL espera a origem no canto inferior esquerdo.
    pixels = np.ascontiguousarray(pixels.reshape(altura, largura, 3)[::-1])

    textura = glGenTextures(1)
    # Usa a unidade 1 para não conflitar com a textura da fonte da interface (unidade 0).
    glActiveTexture(GL_TEXTURE1)
    glBindTexture(GL_TEXTURE_2D, textura)
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, largura, altura, 0, GL_RGB, GL_UNSIGNED_BYTE, pixels)
    glGenerateMipmap(GL_TEXTURE_2D)
    glActiveTexture(GL_TEXTURE0)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_MIRRORED_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_MIRRORED_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    return textura


def init():
    global vaoId, shaderId, modelo_loc, visualizacao_loc, projecao_loc, cor_loc
    global cubos, objetos_moveis, organizador
    global ebo_triangulos_id, ebo_arestas_id
    global camera_loc, direcao_loc, primeira_pessoa_loc, tempo_loc
    global lampada_loc, posicao_lampada_loc, lanterna_loc
    global validacao, interface, destinos

    glClearColor(0.035, 0.045, 0.06, 1.0)
    glEnable(GL_DEPTH_TEST)

    vaoId = glGenVertexArrays(1)
    glBindVertexArray(vaoId)

    vboId = glGenBuffers(1)
    glBindBuffer(GL_ARRAY_BUFFER, vboId)
    # Envia os dados dos vértices para a memória da GPU.
    glBufferData(GL_ARRAY_BUFFER, vertices_array.nbytes, vertices_array, GL_STATIC_DRAW)
    # Descreve ao OpenGL como interpretar cada posição de vértice no buffer.
    glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 3 * 4, ctypes.c_void_p(0))
    glEnableVertexAttribArray(0)

    ebo_triangulos_id = glGenBuffers(1)
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo_triangulos_id)
    glBufferData(
        GL_ELEMENT_ARRAY_BUFFER,
        indices_array.nbytes,
        indices_array,
        GL_STATIC_DRAW,
    )

    indices_arestas_array = np.array(INDICES_ARESTAS, dtype=np.uint8)
    ebo_arestas_id = glGenBuffers(1)
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo_arestas_id)
    glBufferData(
        GL_ELEMENT_ARRAY_BUFFER,
        indices_arestas_array.nbytes,
        indices_arestas_array,
        GL_STATIC_DRAW,
    )

    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo_triangulos_id)
    glBindVertexArray(0)
    glBindBuffer(GL_ARRAY_BUFFER, 0)

    # Carregar Shaders da pasta shaders/
    root_dir = Path(__file__).resolve().parent
    with open(root_dir / "shaders/cubo_vert.glsl", "r", encoding="utf-8") as f: vs_src = f.read()
    with open(root_dir / "shaders/cubo_frag.glsl", "r", encoding="utf-8") as f: fs_src = f.read()

    # Compila o vertex shader, responsável por transformar as posições dos vértices.
    vsId = gls.compileShader(vs_src, GL_VERTEX_SHADER)
    # Compila o fragment shader, responsável pela cor, materiais e iluminação de cada fragmento.
    fsId = gls.compileShader(fs_src, GL_FRAGMENT_SHADER)
    # Liga os dois shaders em um programa executável pela GPU.
    shaderId = gls.compileProgram(vsId, fsId)

    # Carrega a textura da parede (PPM binário) e a envia para a unidade de textura 0.
    global textura_parede_id
    textura_parede_id = carregar_textura_parede(root_dir / "assets/texturas/parede.ppm")
    glUseProgram(shaderId)
    glUniform1i(glGetUniformLocation(shaderId, "texturaParede"), 1)
    glUseProgram(0)

    # Obtém o endereço das variáveis uniformes para enviar matrizes, cores e estados do Python ao shader.
    modelo_loc = glGetUniformLocation(shaderId, "modelo")
    visualizacao_loc = glGetUniformLocation(shaderId, "visualizacao")
    projecao_loc = glGetUniformLocation(shaderId, "projecao")
    cor_loc = glGetUniformLocation(shaderId, "corObjeto")
    camera_loc = glGetUniformLocation(shaderId, "posicaoCamera")
    direcao_loc = glGetUniformLocation(shaderId, "direcaoCamera")
    primeira_pessoa_loc = glGetUniformLocation(shaderId, "primeiraPessoa")
    tempo_loc = glGetUniformLocation(shaderId, "tempo")

    lampada_loc = glGetUniformLocation(shaderId, "lampadaLigada")
    lanterna_loc = glGetUniformLocation(shaderId, "lanternaLigada")

    posicao_lampada_loc = glGetUniformLocation(shaderId, "posicaoLampada")

    # Monta a geometria da sala e os equipamentos que podem ser organizados.
    cubos, objetos_moveis = construir_laboratorio()
    organizador = Organizador(objetos_moveis, cubos)
    validacao = Validacao(objetos_moveis)
    interface = Interface()
    destinos = [(o, Cubo(tuple(o.destino + glm.vec3(0, 0.015, 0)),
                          (0.12 if o.depende_de else 0.3, 0.008,
                           0.12 if o.depende_de else 0.3), (0.9, 0.55, 0.15),
                          colisao_ativa=False)) for o in validacao.obrigatorios]

# Executa um quadro: atualiza o estado do jogo, envia dados ao shader e desenha a cena e a interface.
def render(window=None):
    global objeto_hover

    largura, altura = glfw.get_framebuffer_size(window) if window else (1280, 800)
    if largura <= 0 or altura <= 0:
        return
    agora = glfw.get_time()
    validacao.atualizar(agora)

    # Detectar objetos selecionaveis na mira em primeira pessoa
    if camera.modo_primeira_pessoa and validacao.estado == 'preparado':
        largura_ui, altura_ui = glfw.get_window_size(window)

        alvo = organizador.selecionar(
            largura_ui / 2,
            altura_ui / 2,
            largura_ui,
            altura_ui,
            camera,
            projecao
        )

        if alvo is not None:
            identificador = alvo.identificador

            if (
                identificador in ExperimentoCores.CORES_FRASCOS
                or identificador == 'bequer'
            ):
                objeto_hover = alvo
            else:
                objeto_hover = None
        else:
            objeto_hover = None

    elif camera.modo_primeira_pessoa:
        objeto_hover = None

    # Limpa o quadro anterior e o buffer de profundidade antes de desenhar a nova imagem.
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
    glUseProgram(shaderId)

    # Envia a matriz de câmera (view) para transformar coordenadas do mundo em coordenadas de visão.
    glUniformMatrix4fv(visualizacao_loc, 1, GL_FALSE, glm.value_ptr(camera.view_matrix))
    # Envia a projeção perspectiva, que dá a aparência de profundidade à cena.
    glUniformMatrix4fv(projecao_loc, 1, GL_FALSE, glm.value_ptr(projecao))
    posicao_camera = camera.fp_pos if camera.modo_primeira_pessoa else camera.pos
    glUniform3f(camera_loc, *posicao_camera)
    direcao = camera.direcao_fp() if camera.modo_primeira_pessoa else glm.normalize(camera.alvo - camera.pos)
    glUniform3f(direcao_loc, *direcao)
    glUniform1i(primeira_pessoa_loc, camera.modo_primeira_pessoa)
    glUniform1i(lanterna_loc, lanterna_ligada)
    glUniform1f(tempo_loc, glfw.get_time())

    # Enviar estado da lâmpada para o Shader
    glUniform1i(lampada_loc, lampada_ligada)

    # Enviar posição da lâmpada
    glUniform3f(posicao_lampada_loc, *POSICAO_LAMPADA)
    glUniform3f(glGetUniformLocation(shaderId, 'posicaoAlerta'), *POSICAO_ALERTA)

    glUniform1i(glGetUniformLocation(shaderId, 'luzBancada'), luz_bancada)
    glUniform1f(glGetUniformLocation(shaderId, 'forcaExperimento'),
                validacao.progresso(agora) if validacao.estado != 'organizacao' else 0)
    emissao_loc = glGetUniformLocation(shaderId, 'emissao')
    brilho_loc = glGetUniformLocation(shaderId, 'brilhoMaterial')
    parede_loc = glGetUniformLocation(shaderId, 'paredeDesgastada')
    bequer = validacao.por_id['bequer']
    # Garante que a textura da parede esteja ligada à unidade 1 a cada quadro.
    glActiveTexture(GL_TEXTURE1)
    glBindTexture(GL_TEXTURE_2D, textura_parede_id)
    glActiveTexture(GL_TEXTURE0)
    glBindVertexArray(vaoId)
    # Percorre todos os blocos que compõem o cenário e desenha cada um com seus parâmetros.
    for cubo in cubos:
        if getattr(cubo, 'ocultar_orbital', False) and not camera.modo_primeira_pessoa:
            continue
        reagindo = cubo is bequer.partes[-1] and validacao.estado == 'executando'
        if reagindo:
            progresso = validacao.progresso(agora)
            cubo.cor = (0.18 + 0.2 * progresso, 0.35 + 0.6 * progresso, 0.65 - 0.3 * progresso)
        glUniform1f(emissao_loc, 0.8 if reagindo else 0.0)
        glUniform1f(brilho_loc, 0.7 if cubo in bequer.partes else 0.2)
        glUniform1i(parede_loc, cubo.parede)
        # Envia a transformação e a cor do cubo e solicita seu desenho com triângulos.
        cubo.desenhar(modelo_loc, cor_loc, total_indices)
    glUniform1i(parede_loc, False)
    glUniform1f(brilho_loc, 0)
    glUniform1f(emissao_loc, 0.9)
    if mostrar_destinos and not camera.modo_primeira_pessoa:
        for objeto, marcador in destinos:
            marcador.cor = (0.15, 0.9, 0.45) if validacao.correto(objeto) else (0.9, 0.5, 0.12)
            marcador.desenhar(modelo_loc, cor_loc, total_indices)

    destaque = (
        objeto_hover
        if camera.modo_primeira_pessoa
        else objeto_selecionado or objeto_hover
    )
    
    if destaque is not None:
        glLineWidth(1.0)
        for parte in destaque.partes:
            parte.desenhar_contorno(
                modelo_loc,
                cor_loc,
                ebo_arestas_id,
                ebo_triangulos_id,
            )

    glBindVertexArray(0)
    # O HUD usa coordenadas logicas; funciona tambem com escala de tela do Windows.
    largura_ui, altura_ui = glfw.get_window_size(window) if window else (largura, altura)
    interface.desenhar(largura_ui, altura_ui, validacao, objeto_selecionado,
                      lampada_ligada, luz_bancada, ajuda, agora, camera.modo_primeira_pessoa)

# É o ponto de entrada: cria a janela OpenGL, registra eventos e mantém o loop principal do jogo.
def main():
    if not glfw.init(): raise RuntimeError("Erro ao inicializar GLFW")
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    window = glfw.create_window(1280, 800, "Laboratorio 3D - Resident IVO", None, None)
    if not window:
        glfw.terminate()
        raise RuntimeError("Erro ao criar janela")

    glfw.make_context_current(window)
    configurar_cursor(window, camera.modo_primeira_pessoa)
    glfw.swap_interval(1)

    glfw.set_framebuffer_size_callback(window, lambda w, sw, sh: atualizar_projecao(sw, sh))
    glfw.set_mouse_button_callback(window, mouse_button_callback)
    glfw.set_cursor_pos_callback(window, cursor_position_callback)
    glfw.set_scroll_callback(window, scroll_callback)
    glfw.set_key_callback(window, key_callback)

    init()
    atualizar_projecao(*glfw.get_framebuffer_size(window))

    ultimo_tempo = glfw.get_time()
    # Loop principal do jogo; continua processando eventos, atualizando e renderizando até fechar a janela.
    while not glfw.window_should_close(window):
        glfw.poll_events()
        agora = glfw.get_time()
        # Calcula o tempo entre quadros para que a movimentação não dependa da taxa de FPS.
        delta_tempo = agora - ultimo_tempo
        ultimo_tempo = agora

        camera.mover_fp(window, delta_tempo, glfw, cubos)
        render(window)
        # Apresenta na tela o quadro que acabou de ser renderizado.
        glfw.swap_buffers(window)

    interface.fechar()
    glfw.terminate()

if __name__ == "__main__":
    main()
