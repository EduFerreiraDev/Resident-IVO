class ExperimentoCores:
    # Associação entre os frascos e suas cores.
    CORES_FRASCOS = {
        'frasco_1': 'azul',
        'frasco_2': 'verde',
        'frasco_3': 'vermelho',
    }

    # Resultados possíveis das misturas RGB.
    COMBINACOES = {
        frozenset(('vermelho', 'verde')): (1.0, 1.0, 0.0),
        frozenset(('verde', 'azul')): (0.0, 1.0, 1.0),
        frozenset(('vermelho', 'azul')): (1.0, 0.0, 1.0),
    }

    @classmethod
    def misturar(cls, frasco_a, frasco_b):
        cor_a = cls.CORES_FRASCOS.get(frasco_a)
        cor_b = cls.CORES_FRASCOS.get(frasco_b)

        if cor_a is None or cor_b is None:
            return None

        combinacao = frozenset((cor_a, cor_b))

        return cls.COMBINACOES.get(combinacao)
