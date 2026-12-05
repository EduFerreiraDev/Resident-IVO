import glm


# Controla se os equipamentos estão nos destinos corretos e em que etapa está o experimento.
class Validacao:
    DURACAO = 5.0

    def __init__(self, objetos):
        self.obrigatorios = [o for o in objetos if o.destino is not None]
        self.por_id = {o.identificador: o for o in self.obrigatorios}
        self.estado = 'organizacao'
        self.inicio = None
        self.mensagem = 'Organize os equipamentos nas areas indicadas. H: ajuda.'

    # Verifica posição, dependências e orientação de um equipamento com tolerâncias definidas.
    def correto(self, objeto):
        if objeto.destino is None:
            return False
        if objeto.depende_de and not self.correto(self.por_id[objeto.depende_de]):
            return False
        # Calcula a diferença entre a posição atual do equipamento e seu destino.
        delta = objeto.base - objeto.destino
        tolerancia = 0.12 if objeto.identificador.startswith('tubo_') else 0.23
        if abs(delta.x) > tolerancia or abs(delta.z) > tolerancia or abs(delta.y) > 0.08:
            return False
        if objeto.orientacao is not None:
            erro = abs((objeto.angulo - objeto.orientacao + 180) % 360 - 180)
            if erro > 20:
                return False
        return True

    @property
    def corretos(self):
        return sum(self.correto(o) for o in self.obrigatorios)

    @property
    # Retorna verdadeiro somente quando todos os equipamentos obrigatórios estão corretos.
    def organizado(self):
        return bool(self.obrigatorios) and self.corretos == len(self.obrigatorios)

    # Só inicia a contagem se a organização estiver completa.
    def iniciar_experimento(self, agora):
        if self.estado != 'organizacao':
            return False
        if not self.organizado:
            self.mensagem = 'Experimento bloqueado: organize todos os equipamentos.'
            return False
        self.inicio = agora
        self.estado = 'executando'
        self.mensagem = 'Experimento em andamento. Aguarde a reacao no bequer.'
        return True

    
    # Avança o estado do experimento, cancela se algo sair do lugar ou conclui após a duração prevista.
    def atualizar(self, agora):
        if self.estado == 'executando':
            if not self.organizado:
                self.estado = 'organizacao'
                self.inicio = None
                self.mensagem = 'Experimento cancelado: equipamento fora do lugar.'

            elif agora - self.inicio >= self.DURACAO:
                self.estado = 'preparado'
                self.mensagem = 'Ambiente preparado! Selecione dois frascos com E.'


    # Calcula o progresso entre 0 e 1 para alimentar a barra e os efeitos visuais.
    def progresso(self, agora):
        if self.inicio is None:
            return 0.0
        return max(0.0, min(1.0, (agora - self.inicio) / self.DURACAO))
