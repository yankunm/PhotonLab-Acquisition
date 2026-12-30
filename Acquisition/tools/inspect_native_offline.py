"""Read-only native-trace diagnostics. Output contains summaries, never sample arrays."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np


def inspect(folder):
    folder = Path(folder)
    reports=[]
    for path in sorted(folder.glob('*_TOPTICA_WideScan.csv')):
        before=hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding='utf-8-sig') as stream:
            headers=stream.readline().strip().split(';')
            data=np.loadtxt(stream,delimiter=';',ndmin=2)
        actual=[i for i,h in enumerate(headers) if h=='CTL Wavelength (nm)']
        report={'file':path.name,'sha256':before,'rows':len(data),'channels':headers}
        if len(actual)==1:
            x=data[:,actual[0]];delta=np.diff(x);direction=np.sign(x[-1]-x[0]);ordered=x*(direction or 1)
            report.update(adjacent_duplicates=int(np.sum(delta==0)),duplicate_samples=len(x)-len(np.unique(x)),
                          increasing_steps=int(np.sum(delta>0)),decreasing_steps=int(np.sum(delta<0)),
                          net_span_nm=float(x[-1]-x[0]),largest_step_up_nm=float(np.max(delta)),
                          largest_step_down_nm=float(np.min(delta)),maximum_directional_drawdown_nm=float(np.max(np.maximum.accumulate(ordered)-ordered)),
                          finite=bool(np.all(np.isfinite(data))),set_wavelength_channels=[h for h in headers if 'set' in h.lower() and 'wavelength' in h.lower()])
        else:report['error']='Missing or ambiguous actual wavelength channel'
        metadata=path.with_name(path.name.split('_')[0]+'_metadata.json')
        if metadata.exists():
            record=json.loads(metadata.read_text(encoding='utf-8-sig'))
            report['saved_status']=record.get('status')
            report['saved_qc_error']=record.get('result',{}).get('error')
            snapshot=record.get('details',{}).get('settings_before',{})
            report['unsupported_settings']=[name+'.'+key for name,values in snapshot.items() if isinstance(values,dict)
                                            for key,value in values.items() if isinstance(value,dict) and 'error' in value]
        assert hashlib.sha256(path.read_bytes()).hexdigest()==before,'Input changed during read-only inspection'
        reports.append(report)
    return {'read_only':True,'native_files':reports,'interpretation':'Metrics alone do not prove quantization, fluctuation bounds or absence of return contamination. Review ordered data and acquisition evidence.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('folder',type=Path);args=parser.parse_args()
    print(json.dumps(inspect(args.folder),indent=2,allow_nan=False))
