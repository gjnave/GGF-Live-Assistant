class Units extends AudioWorkletProcessor {
 constructor(){super();this.data=new Float32Array(16000);this.i=0}
 process(input){let x=input[0][0];if(x)for(let sample of x){this.data[this.i++]=sample;if(this.i===16000){this.port.postMessage(this.data,[this.data.buffer]);this.data=new Float32Array(16000);this.i=0}}return true}
}
registerProcessor('units',Units)
