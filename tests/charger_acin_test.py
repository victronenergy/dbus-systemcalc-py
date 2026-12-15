#!/usr/bin/env python3
import unittest

# This adapts sys.path to include all relevant packages
import context

# our own packages
from base import TestSystemCalcBase

# Monkey patching for unit tests
import patches

class TestChargerAcIn(TestSystemCalcBase):
	""" The AC input of chargers is treated like the AC input of an
	    inverter/charger. """
	def __init__(self, methodName='runTest'):
		TestSystemCalcBase.__init__(self, methodName)

	def setUp(self):
		TestSystemCalcBase.setUp(self)
		from delegates.multi import Multi
		Multi.instance.has_onboard_mkx = True

		self._add_device('com.victronenergy.settings',
			values={
				'/Settings/SystemSetup/AcInput1': 1,
				'/Settings/SystemSetup/AcInput2': 2,
			})

	def _add_vebus(self, active_input=0):
		self._add_device('com.victronenergy.vebus.ttyS4',
			product_name='Multi',
			values={
				'/Ac/ActiveIn/L1/P': 123,
				'/Ac/ActiveIn/L1/I': 0.6,
				'/Ac/ActiveIn/ActiveInput': active_input,
				'/Ac/ActiveIn/Connected': 1,
				'/Ac/NumberOfAcInputs': 2,
				'/Ac/Out/L1/P': 100,
				'/Ac/Out/L1/I': 0.4,
				'/Dc/0/Voltage': 12.25,
				'/Dc/0/Current': -8,
				'/DeviceInstance': 0,
				'/Interfaces/Mk2/Connection': '/dev/ttyS4',
				'/Soc': 53.2,
				'/State': 3,
			})

	def _add_charger(self, service='com.victronenergy.charger.ttyUSB2',
			ac=True):
		values = {
			'/Dc/0/Voltage': 12.5,
			'/Dc/0/Current': 20,
			'/ProductId': 0xA340,
		}
		if ac:
			values.update({
				'/Ac/In/L1/P': 300,
				'/Ac/In/L1/I': 1.3,
			})
		self._add_device(service, product_name='charger', values=values)

	def _add_gridmeter(self):
		self._add_device('com.victronenergy.grid.ttyUSB1', {
			'/Ac/L1/Power': 1000,
			'/Ac/L1/Current': 4.3,
		})

	def test_multi_gridmeter(self):
		self._add_vebus()
		self._add_charger()
		self._add_gridmeter()
		self._update_values()
		self._check_values({
			'/Ac/ActiveIn/Source': 1,
			'/Ac/Grid/L1/Power': 1000,
			'/Ac/ConsumptionOnInput/L1/Power': 1000 - 123 - 300,
			'/Ac/ConsumptionOnInput/L1/Current': 4.3 - 0.6 - 1.3,
			'/Ac/ConsumptionOnOutput/L1/Power': 100,
			'/Dc/Charger/Power': 12.5 * 20,
		})

	def test_multi_no_meter(self):
		self._add_vebus()
		self._add_charger()
		self._update_values()
		self._check_values({
			'/Ac/Grid/L1/Power': 123 + 300,
			'/Ac/Grid/L1/Current': 0.6 + 1.3,
			'/Ac/ActiveIn/L1/Power': 123 + 300,
			'/Ac/Genset/L1/Power': None,
			'/Ac/ConsumptionOnInput/L1/Power': 0,
		})

	def test_multi_on_genset(self):
		self._add_vebus(active_input=1)
		self._add_charger()
		self._update_values()
		self._check_values({
			'/Ac/ActiveIn/Source': 2,
			'/Ac/Genset/L1/Power': 123 + 300,
			'/Ac/Grid/L1/Power': None,
		})

	def test_dc_only_gridmeter(self):
		self._add_charger()
		self._add_gridmeter()
		self._add_device('com.victronenergy.dcsystem.ttyUSB3', {
			'/Dc/0/Voltage': 12.5,
			'/Dc/0/Power': 200,
			'/Dc/0/Current': 16,
		})
		self._update_values()
		self._check_values({
			'/Ac/ActiveIn/Source': 1,
			'/Ac/Grid/L1/Power': 1000,
			'/Ac/ConsumptionOnInput/L1/Power': 1000 - 300,
			'/Ac/Consumption/L1/Power': 1000 - 300,
			'/Ac/In/0/ServiceType': 'grid',
			'/Dc/System/Power': 200,
		})

	def test_dc_only_no_meter(self):
		self._add_charger()
		self._update_values()
		self._check_values({
			'/Ac/ActiveIn/Source': 1,
			'/Ac/Grid/L1/Power': 300,
			'/Ac/Grid/L1/Current': 1.3,
			'/Ac/Grid/ProductId': 0xA340,
			'/Ac/In/0/ServiceName': 'com.victronenergy.charger.ttyUSB2',
			'/Ac/In/0/ServiceType': 'charger',
			'/Ac/In/0/Source': 1,
			'/Ac/In/0/Connected': 1,
			'/Ac/In/NumberOfAcInputs': 1,
			'/Ac/ActiveIn/ServiceType': 'charger',
		})

	def test_dc_only_genset_meter(self):
		self._add_charger()
		self._add_device('com.victronenergy.genset.ttyUSB1', {
			'/Ac/L1/Power': 800,
			'/Ac/L1/Current': 3.5,
		})
		self._update_values()
		self._check_values({
			'/Ac/ActiveIn/Source': 2,
			'/Ac/Genset/L1/Power': 800,
			'/Ac/Grid/L1/Power': None,
			'/Ac/ConsumptionOnInput/L1/Power': 800 - 300,
			'/Ac/In/0/ServiceType': 'genset',
		})

	def test_charger_without_ac_in(self):
		# The DC power stands in for the AC input power on L1
		self._add_charger(ac=False)
		self._update_values()
		self._check_values({
			'/Ac/ActiveIn/Source': 1,
			'/Ac/Grid/L1/Power': 12.5 * 20,
			'/Ac/Grid/L1/Current': None,
			'/Ac/Grid/L2/Power': None,
			'/Ac/In/0/ServiceType': 'charger',
			'/Ac/In/NumberOfAcInputs': 1,
			'/Dc/Charger/Power': 12.5 * 20,
		})

	def test_charger_without_ac_in_gridmeter(self):
		self._add_charger(ac=False)
		self._add_gridmeter()
		self._update_values()
		self._check_values({
			'/Ac/ActiveIn/Source': 1,
			'/Ac/Grid/L1/Power': 1000,
			'/Ac/ConsumptionOnInput/L1/Power': 1000 - 12.5 * 20,
			'/Ac/ConsumptionOnInput/L1/Current': 4.3,
			'/Ac/In/0/ServiceType': 'grid',
		})

	def test_charger_without_ac_in_multi(self):
		self._add_vebus()
		self._add_charger(ac=False)
		self._add_gridmeter()
		self._update_values()
		self._check_values({
			'/Ac/ConsumptionOnInput/L1/Power': 1000 - 123 - 12.5 * 20,
		})

	def test_charger_without_ac_power_multiple_outputs(self):
		# All outputs count towards the estimate, and a measured AC current
		# is used when the charger publishes it, as VE.Direct chargers do.
		self._add_device('com.victronenergy.charger.ttyUSB2',
			product_name='charger',
			values={
				'/Dc/0/Voltage': 12.5,
				'/Dc/0/Current': 20,
				'/Dc/1/Voltage': 12.6,
				'/Dc/1/Current': 5,
				'/Dc/2/Voltage': 12.4,
				'/Dc/2/Current': None,
				'/Ac/In/L1/I': 1.2,
			})
		self._update_values()
		self._check_values({
			'/Ac/Grid/L1/Power': 12.5 * 20 + 12.6 * 5,
			'/Ac/Grid/L1/Current': 1.2,
			'/Dc/Charger/Power': 12.5 * 20,
		})

	def test_charger_without_data(self):
		self._add_device('com.victronenergy.charger.ttyUSB2',
			product_name='charger',
			values={
				'/Dc/0/Voltage': None,
				'/Dc/0/Current': None,
			})
		self._update_values()
		self._check_values({
			'/Ac/ActiveIn/Source': None,
			'/Ac/Grid/L1/Power': None,
			'/Ac/In/NumberOfAcInputs': 0,
		})

if __name__ == '__main__':
	unittest.main()
