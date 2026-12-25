"""Bounded adapter to OpenUltron's pinned Apache-2.0 AST calculator."""
import ast,json,math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'third_party'/'openultron'/'src'
FUNCS={'abs','round','min','max','sqrt','log','ln','log10','log2','sin','cos','tan','ceil','floor'}
BINOPS=(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.FloorDiv,ast.Mod,ast.Pow)
def evaluate(expression):
    if not isinstance(expression,str) or not 1<=len(expression)<=160:raise ValueError('Expression must contain 1–160 characters.')
    tree=ast.parse(expression.replace('^','**'),mode='eval')
    if sum(1 for _ in ast.walk(tree))>64:raise ValueError('Math expression is too complex.')
    def check(node):
        if isinstance(node,ast.Constant):
            if type(node.value) not in (int,float) or not math.isfinite(node.value) or abs(node.value)>1e12:raise ValueError('Numeric constant exceeds limit.')
            # Force floating arithmetic to bound intermediate powers/products.
            node.value=float(node.value)
        elif isinstance(node,ast.BinOp) and isinstance(node.op,BINOPS):
            if isinstance(node.op,ast.Pow):
                exponent=node.right
                if isinstance(exponent,ast.UnaryOp) and isinstance(exponent.op,(ast.UAdd,ast.USub)):exponent=exponent.operand
                if not isinstance(exponent,ast.Constant) or type(exponent.value) not in (int,float) or abs(exponent.value)>12:raise ValueError('Power requires a literal exponent between -12 and 12.')
            check(node.left);check(node.right)
        elif isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):check(node.operand)
        elif isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in FUNCS and not node.keywords:
            argc=len(node.args);name=node.func.id
            if not (1<=argc<=4):raise ValueError('Function argument limit.')
            if name not in {'min','max','log'} and argc!=1:raise ValueError('Function expects one argument.')
            if name=='log' and argc>2:raise ValueError('Log expects one or two arguments.')
            for arg in node.args:check(arg)
        elif isinstance(node,ast.Name) and node.id in {'pi','e'}:pass
        else:raise ValueError('Only bounded arithmetic and simple math functions are supported.')
    check(tree.body)
    sys.path.insert(0,str(SRC))
    # Use the original Python evaluator, not the optional Rust tool or imports from user code.
    from ultron.tools.calculator import _safe_eval_node
    value=_safe_eval_node(tree.body)
    if type(value) not in (int,float) or not math.isfinite(value) or abs(value)>1e100:raise ValueError('Result exceeds the finite numeric limit.')
    return format(value,'.13g')

if __name__=='__main__':
    try:
        obj=json.loads(sys.stdin.read(4096));result=evaluate(obj['expression']);print(json.dumps({'ok':True,'value':result}))
    except (ArithmeticError,ValueError,TypeError,SyntaxError,KeyError,OverflowError):
        print(json.dumps({'ok':False,'error':'Invalid or out-of-range arithmetic. Check syntax, divisors and limits.'}))
    except Exception:
        print(json.dumps({'ok':False,'error':'Pinned OpenUltron calculator unavailable.'}))
