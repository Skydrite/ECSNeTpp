# ECSNeT++
ECSNeT++ is a toolkit for simulating Distributed Stream Processing applications on edge and
cloud environments. It is built on [OMNeT++](https://omnetpp.org/) and the
[INET framework](https://inet.omnetpp.org/).

This fork extends ECSNeT++ for the SLAG thesis project (transit tier, link-cost model, per-sink
P99/SLA, online re-placement over TCP). **Developer guide: [`code_documentation/README.md`](code_documentation/README.md).**

For more information on the original toolkit, contact [gamarasinghe@student.unimelb.edu.au](mailto:gamarasinghe@student.unimelb.edu.au).

# Dependencies
* [OMNeT++ 5.5.2](https://omnetpp.org/)
* [INET Framework 3.6.5](https://inet.omnetpp.org/) (upstream used 3.6.0)
* [TinyXML2](http://www.grinninglizard.com/tinyxml2/)

# Building the project

Inside the OMNeT++ environment, run ```make``` from the repository root.

# Running the example

```sh
cd simulations
./run_scripts/run    # runs the AggNet-Simple config from simulations/omnetpp.ini
```

Results are written to ```simulations/results``` (see the developer guide).

# Extending the project

## Host devices

Extend INET's ```WirelessHost``` for an IEEE 802.11 wireless device, or ```StandardHost``` for an Ethernet host.
See the ```src/host``` package for examples.

### Network Support
We have created a [LTE plugin](https://github.com/sedgecloud/ECSNeT-LTE-Plugin) for ECSNeT++ to add LTE User Plane connectivity to the networking model using the [SimuLTE simulation tool](http://simulte.com/index.html).
An example is available in the github project of the plugin.

Other network models can be adopted into ECSNeT++ the same way, by creating hosts that use them.

## Distributed Stream Processing application

The ```StreamingSource```, ```StreamingOperator``` and ```StreamingSink``` modules are the sources, operators and sinks in the topology. ECSNeT++
expects an adjacency matrix of the application topology (see ```configs/aggnet/1.txt```) and a placement plan
(see ```configs/aggnet/1.xml```).

An example placement plan is shown below. The XML schema for generating the placement plan is available [here](https://github.com/sedgecloud/ECSNeTpp/blob/master/src/configs/placement-plan-schema.xsd).

```xml
<?xml version="1.0" ?>
<devices>
  <device>
    <name>danio-2</name>
    <index-range>0..49</index-range>
    <tasks>
      <task>
        <name>source</name>
        <category>source</category>
        <type>ecsnetpp.stask.StreamingSource</type>
        <processingdelay>
          <measuredtime>33406899</measuredtime>
        </processingdelay>
        <msgsize>6880</msgsize>
        <sourceevdistribution>
          <name>FixedSourceEventRateDistribution</name>
          <type>ecsnetpp.model.source.eventrate.FixedSourceEventRateDistribution</type>
        </sourceevdistribution>			
      </task>
      <task>
        <name>parser</name>
        <category>operator</category>
        <type>ecsnetpp.stask.StreamingOperator</type>
        <selectivitydistribution>
          <name>FixedSelectivityDistribution</name>
          <type>ecsnetpp.model.operator.selectivity.FixedSelectivityDistribution</type>
          <values>
            <selectivityratio>2</selectivityratio>
          </values>
        </selectivitydistribution>
          .
          .
          .
      </task>
    </tasks>
  </device>
  <device>
    <name>stargazer3</name>
    <index-range>0</index-range>
    <tasks>
      .
      .
      .
    </tasks>
  </device>
</devices>
```

### Source Characteristics

##### Source Event Rate
Extend `ecsnetpp.model.source.eventrate.ISourceEventRateDistribution` for a different source event rate.
`FixedSourceEventRateDistribution` in the same package is an example.

#### Source Message Size
Extend `ecsnetpp.model.source.msgsize.IMessageSizeDistribution` for a different message size.
`FixedMessageSizeDistribution` in the same package is an example.

### Operator Characteristics

#### Operator Selectivity Ratio
Extend `ecsnetpp.model.operator.selectivity.IOperatorSelectivityDistribution` for a different selectivity ratio.
`FixedSelectivityDistribution` in the same package is an example.

#### Operator Productivity Ratio
Extend `ecsnetpp.model.operator.productivity.IOperatorProductivityDistribution` for a different productivity ratio.
`FixedProductivityDistribution` in the same package is an example.

## CPU Scheduling

### Changing the behaviour of the CPU scheduler
The default is a round-robin scheduler that picks the CPU core for each streaming event. For another strategy, implement the `ecsnetpp.cpu.scheduling.ICpuCoreScheduler` interface and set it on the host with the `cpuCoreSchedulerType` parameter (the host devices show `ecsnetpp.cpu.scheduling.RoundRobinCpuCoreScheduler` in use).
