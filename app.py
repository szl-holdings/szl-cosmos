import gradio as gr
from catalog import load_snapshot, hologram, ledger_rows

snapshot = load_snapshot()
with gr.Blocks(title='SZL Cosmos - Public Estate Inventory') as demo:
    gr.Markdown('# SZL Cosmos\nPublic Hub metadata snapshot. Not evidence of training, evaluation, production readiness or revenue.')
    gr.Markdown('Observed at: '+snapshot['observed_at'])
    gr.HTML(hologram(snapshot))
    gr.Markdown('## Observed public inventory')
    gr.Dataframe(value=ledger_rows(snapshot), headers=['kind','repository','revision','updated UTC','downloads'], interactive=False)
    gr.Markdown('The visual is illustrative. See the source-bound inventory for the exact observed revisions.')
if __name__ == '__main__':
    demo.launch(server_name='0.0.0.0', server_port=7860)
