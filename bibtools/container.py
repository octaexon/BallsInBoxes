import logging
from collections import OrderedDict

from bibtools.parameter import Parameter


class ParameterDict(OrderedDict):
    ''' OrderedDict holding Parameter objects '''

    def __init__(self):
        ''' initializes empty base OrderedDict '''
        super().__init__()


    # names of parameters that set_values_from_dict must find; subclasses
    # override this. Absent parameters not listed keep their current values.
    required = ()

    def set_values_from_dict(self, values):
        ''' sets values of parameters

            arguments:
            ----------
            values : dict
                parameter name -> parameter value

            raises:
            -------
            KeyError : if any parameter named in self.required is absent
        '''
        missing = []
        for parameter in self.values():
            name = parameter.key.name
            if name not in values:
                if name in self.required:
                    missing.append(name)
                continue
            try:
                parameter.values = values[name]
            except ValueError as err:
                logger = logging.getLogger(__name__)
                logger.warning('invalid values supplied to parameter')
                raise err

        if missing:
            logger = logging.getLogger(__name__)
            logger.error('missing required parameter(s): {}'.format(', '.join(missing)))
            raise KeyError(missing)
