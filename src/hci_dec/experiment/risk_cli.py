"""Separate selection and calibration CLI paths; inference accepts only predictors."""
from . import risk_training as t
from .artifacts import parse

COMMANDS=('experiment-risk-select','experiment-risk-select-verify','experiment-risk-calibrate','experiment-risk-calibrate-verify','experiment-risk-predict')


def register(subparsers):
    for name in COMMANDS:
        cmd=subparsers.add_parser(name,help='Step 4.3: '+name.removeprefix('experiment-risk-'))
        if name!='experiment-risk-predict':
            cmd.add_argument('--design',required=True)
            cmd.add_argument('--expected-design',required=True)
            cmd.add_argument('--as-of',type=int,required=True)
        if 'select' in name:
            for role in ('train','development'):
                cmd.add_argument('--'+role,required=True)
                cmd.add_argument('--expected-'+role,required=True)
        if name!='experiment-risk-select':
            cmd.add_argument('--selection',required=True)
            cmd.add_argument('--expected-selection',required=True)
        if 'calibrate' in name:
            cmd.add_argument('--calibration',required=True,help='CALIBRATION dataset directory')
            cmd.add_argument('--expected-calibration',required=True,help='CALIBRATION dataset manifest SHA-256')
        if name in ('experiment-risk-calibrate-verify','experiment-risk-predict'):
            cmd.add_argument('--model',required=True,help='Fitted calibration artifact directory')
            cmd.add_argument('--expected-model',required=True)
        if name in ('experiment-risk-select','experiment-risk-calibrate'):
            cmd.add_argument('--out',required=True)
        if name=='experiment-risk-predict':
            cmd.add_argument('--values',required=True,help='JSON array of four nullable public predictors')


def execute(a):
    if a.command=='experiment-risk-predict':
        return t.predict_risk(a.selection,a.expected_selection,a.model,a.expected_model,parse(a.values))
    common=(a.design,a.expected_design)
    if 'select' in a.command:
        args=(*common,a.train,a.expected_train,a.development,a.expected_development,a.as_of)
        return t.build_selection(*args,a.out) if a.command=='experiment-risk-select' else t.verify_selection(*args,a.selection,a.expected_selection)
    args=(*common,a.selection,a.expected_selection,a.calibration,a.expected_calibration,a.as_of)
    return t.build_calibration(*args,a.out) if a.command=='experiment-risk-calibrate' else t.verify_calibration(*args,a.model,a.expected_model)
