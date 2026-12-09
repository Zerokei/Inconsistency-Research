
import pytest

from scanner.authorization.registered_roles import ReferenceUse
from scanner.authorization.record_delivery import normalize


@pytest.mark.parametrize(('version','unchecked','expected'),[
    ((0,6),False,255), ((0,8),True,255), ((0,8),False,None),
])
def test_subtraction_uses_compiler_width_and_arithmetic_mode(version,unchecked,expected):
    use=ReferenceUse.__new__(ReferenceUse)
    use.version=version
    use.terms=[None,['index',8,9],['num','1'],['op','-','uint8',1,2,unchecked]]
    evaluate=use.specialize(1,0)
    if expected is None:
        with pytest.raises(ArithmeticError):
            evaluate(3)
    else:
        assert evaluate(3)==expected


def test_singleton_requires_the_same_collection_and_all_outer_keys():
    pool=('index',('state',9),('argument','A0'))
    collection=('argument','A2')
    def record(index,values=collection,scope=pool):
        return ('index',scope,('index',values,index))
    assert normalize(record(('unknown index',1,2)))==normalize(record(('num','0')))
    assert normalize(record(('num','1'))) is None
    assert normalize(record(('num','0'),('argument','A3')))!=normalize(record(('num','0')))
    assert normalize(record(('num','0'),scope=('state',8)))!=normalize(record(('num','0')))
